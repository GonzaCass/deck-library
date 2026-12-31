"""The PS5 section against a console made of a plain dictionary: {path: contents}."""
import json
import os
import re
import socket
import struct
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from deck_library import ps5_ftp, ps5_rules, ps5_send, ui_tools
from deck_library.models import Store
from deck_library.ui_bridge import BridgeState, _localized_form

ROOT = Path(__file__).resolve().parent.parent
HOME = '/data/homebrew/'


class FakeConsole:
    """Answers like the FTP server of a PS5. `refuse(line)` returns a reply to give instead."""

    def __init__(self, files):
        self.files, self.folders, self.commands, self.refuse, self.space = dict(files), set(), [], lambda line: None, None
        self.decrypts = None  # whether a new connection starts decrypting executables. None: the server cannot
        self.server = socket.create_server(('127.0.0.1', 0))
        self.target = self.server.getsockname()
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                control, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.talk, args=(control,), daemon=True).start()

    def close(self):
        self.server.close()

    def is_folder(self, path):
        return path in self.folders or any(name.startswith(path + '/') for name in (*self.files, *self.folders))

    def talk(self, control):
        reply = lambda text: control.sendall((text + '\r\n').encode())
        origin = ''
        data = None
        decrypting = self.decrypts
        try:
            reply('220 listo')
            for raw in control.makefile('rb'):
                line = raw.decode().rstrip('\r\n')
                self.commands.append(line)
                verb, _, path = line.partition(' ')
                other = self.refuse(line)
                if other:
                    if data:
                        data.close()
                        data = None
                    reply(other)
                elif verb == 'USER':
                    reply('230 ok')
                elif verb == 'TYPE':
                    reply('200 ok')
                elif verb == 'SELF':
                    decrypting = None if self.decrypts is None else not decrypting
                    reply('502 no se' if decrypting is None else f'226 SELF transfer mode {"enabled" if decrypting else "disabled"}')
                elif verb == 'AVBL':
                    reply('500 no se' if self.space is None else f'213 {self.space}')
                elif verb == 'PASV':
                    data = socket.create_server(('127.0.0.1', 0))
                    port = data.getsockname()[1]
                    reply(f'227 Entering Passive Mode (10,0,0,1,{port >> 8},{port & 255}).')
                elif verb == 'MKD':
                    if self.is_folder(path):
                        reply('550 File exists')
                    else:
                        self.folders.add(path)
                        reply('226 ok')
                elif verb == 'DELE':
                    reply('226 ok' if self.files.pop(path, None) is not None else '550 no existe')
                elif verb == 'RMD':
                    full = any(name.startswith(path + '/') for name in (*self.files, *self.folders))
                    self.folders.discard(path)
                    reply('550 no vacia' if full else '226 ok')
                elif verb == 'RNFR':
                    origin = path
                    reply('350 a donde')
                elif verb == 'RNTO':
                    for name in [name for name in self.files if name == origin or name.startswith(origin + '/')]:
                        self.files[path + name[len(origin):]] = self.files.pop(name)
                    self.folders = {path + name[len(origin):] if name == origin or name.startswith(origin + '/') else name for name in self.folders}
                    reply('226 ok')
                elif verb == 'STOR':
                    reply('150 va')
                    with data.accept()[0] as channel:
                        self.files[path] = b''.join(iter(lambda: channel.recv(65536), b''))
                    data.close()
                    data = None
                    reply('226 ok')
                elif verb in ('LIST', 'RETR'):
                    body = self.files.get(path) if verb == 'RETR' else self.listing(path)
                    if verb == 'RETR' and decrypting and body and body.startswith(b'SELF'):
                        body = b'\x7fELF' + body[4:]
                    if body is None:
                        data.close()
                        reply('550 no existe')
                    else:
                        reply('150 va')
                        with data.accept()[0] as channel:
                            channel.sendall(body)
                        data.close()
                        reply('226 fin')
                    data = None
        except OSError:
            pass
        finally:
            control.close()

    def listing(self, path):
        if not self.is_folder(path):
            return None
        rows = {}
        for name in (*self.files, *self.folders):
            if name.startswith(path + '/'):
                first, *rest = name[len(path) + 1:].split('/')
                rows[first] = None if rest or name in self.folders else self.files[name]
        lines = ['drwxrwxrwx 2 1 0 65536 Dec 29 03:33 .']
        lines += [f'drwxrwxrwx 2 1 0 65536 Dec 29 03:33 {n}' if d is None else f'-rw-rw-rw- 1 1 0 {len(d)} Dec 28 20:06 {n}' for n, d in rows.items()]
        return ('\r\n'.join(lines) + '\r\n').encode()


def param(name):
    return json.dumps({'localizedParameters': {'defaultLanguage': 'es-ES', 'es-ES': {'titleName': name}}}).encode()


def nsp(title):
    name = title.encode() + b'0' * 15 + b'5.tik\0'
    return b'PFS0' + struct.pack('<III', 1, len(name), 0) + bytes(24) + name + os.urandom(50)


KEYS = b'header_key = ' + b'a1' * 32 + b'\nmaster_key_12 = ' + b'b2' * 16 + b'\n'


class Ps5Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        environment = patch.dict(os.environ, {'HOME': str(self.home), 'XDG_DATA_HOME': str(self.home / '.local/share')})
        environment.start()
        self.addCleanup(environment.stop)
        self.console = FakeConsole({HOME + code + '/eboot.bin': b'x' for code in ('PPSA99016', 'PPSA98510-1.2.zip-app', 'PPSA99309', 'PPSA99209')})
        self.addCleanup(self.console.close)
        self.console.files[HOME + 'PPSA99309/sce_sys/param.json'] = param('The Wind Waker')
        self.roms = self.home / 'Emulation/roms'

    def add(self, path, data):
        path = self.home / 'Emulation' / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def library(self):
        self.add('roms/gba/Juego.gba', b'g' * 3000)
        self.add('roms/gba/Otro ñ.gba', b'o' * 2000)
        self.add('roms/gba/gba_bios.gba', b'no')
        self.add('roms/psx/Disco (Pista 1).bin', b'p' * 5000)
        self.add('roms/psx/Disco.cue', b'FILE "Disco (pista 1).bin" BINARY\n  TRACK 01 MODE2/2352\n')
        self.add('roms/psx/Sin pista.cue', b'FILE "falta.bin" BINARY\n')
        self.add('roms/switch/Juego [0100AAAA00010000].nsp', nsp('0100aaaa00010000'))
        self.add('roms/switch/Juego [v65536].nsp', nsp('0100aaaa00010800'))
        self.add('roms/switch/Juego [v131072].nsp', nsp('0100aaaa00010800'))
        self.add('roms/switch/Juego DLC.nsp', nsp('0100aaaa00011001'))
        self.add('roms/snes/Nada.sfc', b's' * 100)
        disc = bytearray(0x20)
        disc[:6], disc[0x1c:] = b'GZLE01', bytes.fromhex('c2339f3d')
        self.add('roms/gc/Zelda.iso', bytes(disc) + b'z' * 100)
        disc[3] = ord('P')
        self.add('roms/gc/Wind Waker Europa.iso', bytes(disc))
        self.add('bios/eden/keys/prod.keys', KEYS)
        for index in range(3):
            self.add(f'bios/eden/firmware/{index:032x}{".cnmt" if not index else ""}.nca', os.urandom(500))

    def search(self):
        with patch('deck_library.discovery.emudeck_paths', return_value={'roms': self.roms, 'bios': self.home / 'Emulation/bios'}):
            return ps5_send.search(self.console.target, ps5_send.local_files(Store(self.home / 'state')))

    def leftovers(self):
        return [name for name in self.console.files if name.startswith(ps5_send.STAGE)]

    def test_addresses_stay_on_the_local_network(self):
        self.assertEqual(ps5_ftp.address(' 192.168.1.30 '), ('192.168.1.30', 2121))
        self.assertEqual(ps5_ftp.address('10.0.0.2:1337'), ('10.0.0.2', 1337))
        for wrong in ('', '8.8.8.8', 'ps5.local', '192.168.1.30:0', '192.168.1.30:x', '192.168.1.300'):
            with self.assertRaises(ValueError):
                ps5_ftp.address(wrong)
        with self.assertRaises(ValueError):
            ps5_ftp.checked('/data/../system')

    def test_listing_lines(self):
        entry = ps5_ftp.parse_line('-rw-rw-rw- 1 1 0 5000000000 Dec 28 20:06 Un juego  con espacios.iso')
        self.assertEqual((entry.name, entry.folder, entry.size), ('Un juego  con espacios.iso', False, 5000000000))
        self.assertIsNone(ps5_ftp.parse_line('drwxrwxrwx 2 1 0 65536 Dec 29 03:33 ..'))
        self.assertIsNone(ps5_ftp.parse_line('total 5'))

    def test_search_matches_what_each_app_can_open(self):
        self.library()
        result = self.search()
        rows = {row['system']: row for row in result['emulators']}
        self.assertEqual([game.name for game in rows['gba']['games']], ['Juego', 'Otro ñ'])
        self.assertEqual([(game.name, len(game.files)) for game in rows['psx']['games']], [('Disco', 2)])
        switch, = rows['switch']['games']
        self.assertEqual((switch.name, switch.detail, len(switch.files)), ('Juego', 'Con actualización y DLC', 3))
        self.assertIn('Juego [v131072].nsp', switch.names)
        port, = result['ports']
        self.assertEqual((port['name'], [option.name for option in port['options']]), ('The Wind Waker', ['Zelda.iso']))
        self.assertEqual(port['rejected'], [('Wind Waker Europa.iso', 'Es la versión de Europa.')])
        self.assertEqual([(need['kind'], bool(need['item'])) for need in result['needs'] if need['kind'] != 'bios'], [('switchkeys', True), ('switchfw', True)])
        self.assertIn(('Snes9x PS5', 'MisterTemaki/snes9xPS5', [('Super Nintendo', 1)]), result['suggested'])

    def test_everything_arrives_identical_and_is_not_sent_twice(self):
        self.library()
        result = self.search()
        items = [game for row in result['emulators'] for game in row['games']] + [need['item'] for need in result['needs'] if need['item']]
        items += result['ports'][0]['options']
        outcome = ps5_send.send(self.console.target, items)
        self.assertEqual((len(outcome['sent']), outcome['failed']), (len(items), []))
        for item in items:
            for file, name in zip(item.files, item.names):
                self.assertEqual(self.console.files[item.folder + '/' + name], file.path.read_bytes())
        for path in ('/data/PS5GBA/games/Otro ñ.gba', '/data/SwanStationPS5/games/Disco/Disco.cue', '/data/prosperoeden/keys/prod.keys', HOME + 'PPSA99309/Zelda.iso'):
            self.assertIn(path, self.console.files)
        self.assertEqual(self.leftovers(), [])
        again = self.search()
        self.assertTrue(all(game.there for row in again['emulators'] for game in row['games']))
        self.assertEqual((again['ports'], [need for need in again['needs'] if need['kind'] != 'bios']), ([], []))
        repeated = ps5_send.send(self.console.target, items[:1])
        self.assertEqual([reason for _, reason in repeated['failed']], ['Ya está en la PS5.'])

    def test_the_folder_chosen_in_prosperoeden_is_used(self):
        self.library()
        settings = '/data/prosperoeden/config/prosperoeden.json'
        self.console.files[settings] = b'{"game_files": "/data/mios/"}'
        self.assertEqual({row['system']: row for row in self.search()['emulators']}['switch']['games'][0].folder, '/data/mios/roms/Juego')
        self.console.files[settings] = b'{"game_files": "/mnt/usb0/juegos"}'
        self.assertEqual({row['system']: row for row in self.search()['emulators']}['switch']['blocked'], '/mnt/usb0/juegos')

    def test_one_failure_does_not_stop_the_others(self):
        self.library()
        games = {row['system']: row for row in self.search()['emulators']}['gba']['games']
        self.console.refuse = lambda line: '451 no se pudo' if line.startswith('STOR') and line.endswith('/Juego.gba') else None
        outcome = ps5_send.send(self.console.target, games)
        self.assertEqual(([item.name for item in outcome['sent']], [item.name for item, _ in outcome['failed']]), (['Otro ñ'], ['Juego']))
        self.assertNotIn('/data/PS5GBA/games/Juego.gba', self.console.files)
        self.assertEqual(self.leftovers(), [])

    def test_a_full_console_stops_the_batch(self):
        self.library()
        games = {row['system']: row for row in self.search()['emulators']}['gba']['games']
        self.console.refuse = lambda line: '452 No space left on device' if line.startswith('STOR') else None
        outcome = ps5_send.send(self.console.target, games)
        self.assertEqual((outcome['stopped'], len(outcome['failed'])), ('La PS5 se quedó sin espacio.', 1))
        self.console.refuse, self.console.space = lambda line: None, 10
        with self.assertRaisesRegex(ValueError, 'espacio'):
            ps5_send.send(self.console.target, games)

    def test_cancelling_leaves_nothing_half_sent(self):
        self.library()
        big = self.add('roms/gba/Grande.gba', os.urandom(5 * 1024 * 1024))
        games = {row['system']: row for row in self.search()['emulators']}['gba']['games']
        cancel, texts = threading.Event(), []

        def progress(text):
            texts.append(text)
            if re.search(r': [1-9]', text):
                cancel.set()
        outcome = ps5_send.send(self.console.target, sorted(games, key=lambda item: item.name != 'Grande'), progress, cancel)
        self.assertTrue(outcome['cancelled'])
        self.assertEqual((outcome['sent'], outcome['failed'], self.leftovers()), ([], [], []))
        self.assertFalse([name for name in self.console.files if name.startswith('/data/PS5GBA')])
        self.assertTrue(texts[0].startswith('Copiando Grande (1 de 3): 0 de 5 MB'))
        self.assertTrue(big.exists())

    def test_chosen_keys_and_firmware(self):
        keys = self.home / 'mis.keys'
        keys.write_bytes(KEYS)
        (self.home / 'title.keys').write_bytes(b'0100aaaa000100000000000000000005 = ' + b'c3' * 16 + b'\n')
        self.assertEqual([file.name for file in ps5_send.picked_keys(keys)], ['prod.keys', 'title.keys'])
        with self.assertRaisesRegex(ValueError, 'prod.keys'):
            ps5_send.picked_keys(self.home / 'title.keys')
        package = self.home / 'firmware.zip'
        with zipfile.ZipFile(package, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('a' * 32 + '.cnmt.nca', b'meta' * 100)
            archive.writestr('dentro/' + 'b' * 32 + '.nca/00', b'dato' * 1000)
            archive.writestr('leeme.txt', b'no')
        files = ps5_send.picked_firmware(package)
        self.assertEqual({file.name for file in files}, {'a' * 32 + '.cnmt.nca', 'b' * 32 + '.nca'})
        item = ps5_send.Item('PPSA99016', 'Firmware', files, '/data/prosperoeden/firmware', [file.name for file in files])
        self.assertEqual(ps5_send.send(self.console.target, [item])['failed'], [])
        self.assertEqual(self.console.files['/data/prosperoeden/firmware/' + 'b' * 32 + '.nca'], b'dato' * 1000)
        with zipfile.ZipFile(package, 'w') as archive:
            archive.writestr('otra cosa.txt', b'no')
        with self.assertRaisesRegex(ValueError, 'firmware completo'):
            ps5_send.picked_firmware(package)

    def test_nintendo_64_byte_order(self):
        data = bytes.fromhex('80371240') + bytes(range(4, 64))
        swapped = bytes(data[i ^ 1] for i in range(len(data)))
        little = bytes(data[i ^ 3] for i in range(len(data)))
        self.assertEqual([ps5_rules.big_endian(value) for value in (data, swapped, little)], [data] * 3)
        self.assertIsNone(ps5_rules.big_endian(b'otra cosa'))

    def test_the_section_from_the_interface(self):
        self.library()
        state = BridgeState(Store(self.home / 'state'), ROOT)
        self.assertEqual([card['id'] for card in ui_tools.available(state, 'ps5')], ['ps5-games', 'ps5-files', 'ps5-updates', 'ps5-catalog', 'ps5-saves', 'ps5-sites'])
        self.assertFalse([card for card in ui_tools.available(state, 'app') if card['group'] == 'PS5'])
        address = '%s:%s' % self.console.target

        def job(tool, name, **values):
            started = ui_tools.run(state, tool, '', name, values, background=True)['job']
            for _ in range(500):
                if started['status'] != 'running':
                    return started
                threading.Event().wait(.02)
            self.fail('no terminó')
        with patch('deck_library.discovery.emudeck_paths', return_value={'roms': self.roms, 'bios': self.home / 'Emulation/bios'}):
            with self.assertRaisesRegex(ValueError, 'Buscar primero'):
                ui_tools.run(state, 'ps5-games', '', 'send', {})
            self.assertIn(address, ui_tools.run(state, 'ps5-games', '', 'search', {'address': address})['message'])
        form = ui_tools.form(state, 'ps5-games')
        json.dumps(_localized_form(form))
        console = next(item for item in form['fields'] if item.get('key') == 'console')
        gba = next(option['id'] for option in console['options'] if 'Advance' in option['label'])
        checks = next(item for item in ui_tools.form(state, 'ps5-games', values={'console': gba})['fields'] if item['type'] == 'checks')
        ended = job('ps5-games', 'send', console=gba, **{checks['key']: [checks['options'][0]['id']]})
        self.assertEqual((ended['status'], ended['message']), ('done', 'Copiados a la PS5: 1 de 1'))
        self.assertIn('/data/PS5GBA/games/Juego.gba', self.console.files)
        after = next(item for item in ui_tools.form(state, 'ps5-games')['fields'] if item['type'] == 'checks')
        self.assertEqual([option['label'] for option in after['options']], ['Otro ñ'])
        self.assertEqual(job('ps5-games', 'send', console=gba)['status'], 'error')
        needs = [item for item in ui_tools.form(state, 'ps5-files')['fields'] if item['type'] == 'rows'][-1]['rows']
        keys = next(item for item in needs if item['title'] == 'Claves de Switch')
        self.assertIn('ProsperoEden', job('ps5-files', keys['actions'][0]['id'])['message'])
        self.assertEqual(self.console.files['/data/prosperoeden/keys/prod.keys'], KEYS)
        self.assertNotIn('a1a1', json.dumps([ui_tools.form(state, 'ps5-files'), list(state.jobs.values())]))
        self.assertIn(address, form['fields'][0]['rows'][0]['title'])
        ui_tools.run(state, 'ps5-games', '', 'other', {})
        again = ui_tools.form(state, 'ps5-games')
        self.assertEqual((again['fields'][0]['value'], [item['id'] for item in again['actions']]), (address, ['search']))


if __name__ == '__main__':
    unittest.main()
