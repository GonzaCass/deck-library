"""The linked PC can list and read original games, and nothing else."""
import base64
import http.client
import json
from pathlib import Path
import shutil
import ssl
import tempfile
import unittest
from unittest import mock

from deck_library import game_files
from deck_library.lan_transfer import Receiver
from deck_library.models import Store


class GameFileTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.base = Path(self.workspace.name)
        roms = self.base / 'roms'
        (roms / 'ps2' / 'sub').mkdir(parents=True)
        (roms / 'gc').mkdir()
        self.game = roms / 'ps2' / 'sub' / 'Juego ñ.iso'
        self.game.write_bytes(bytes(range(256)) * 10)
        (roms / 'gc' / 'disco.iso').write_bytes(b'GZLE01')
        (roms / 'ps2' / 'notas.txt').write_text('no')
        (self.base / 'privado.iso').write_bytes(b'secreto')
        try:
            (roms / 'ps2' / 'enlace.iso').symlink_to(self.base / 'privado.iso')
        except OSError:
            pass
        self.roms = roms

    def test_list(self):
        rows = game_files.catalogue(game_files.scan(None, [self.roms]))['files']
        self.assertEqual({(row['system'], row['folder'], row['name'], row['size']) for row in rows},
                         {('ps2', 'sub', 'Juego ñ.iso', 2560), ('gamecube', '.', 'disco.iso', 6)})
        self.assertNotIn(str(self.base), json.dumps(rows))
        self.assertEqual(base64.b64decode(next(row for row in rows if row['system'] == 'ps2')['head']), bytes(range(128)))

    def test_bios(self):
        folder = self.base / 'bios'
        folder.mkdir()
        ps1 = bytearray(512 * 1024)
        ps1[0x108:0x108 + 27] = b'Sony Computer Entertainment'
        ps2 = bytearray(4 * 1024 * 1024)
        ps2[0x2700:0x2710] = b'RESET'.ljust(12, b'\0') + (0x2700).to_bytes(4, 'little')
        ps2[0x2710:0x2720] = b'ROMDIR'.ljust(12, b'\0') + (0x35).to_bytes(4, 'little')
        ps2[0x2720:0x2730] = b'ROMVER'.ljust(12, b'\0') + (16).to_bytes(4, 'little')
        ps2[0x2740:0x274e] = b'0200EC20040614'
        for name, data in {'uno.bin': ps1, 'repetido.bin': ps1, 'dos.bin': ps2, 'otro.rom': bytes(512 * 1024)}.items():
            (folder / name).write_bytes(data)
        rows = game_files.catalogue(game_files.scan_bios(None, [folder]))['files']
        self.assertEqual([(row['system'], row['name'], row['bios']['console']) for row in rows],
                         [('bios', 'dos.bin', 'ps2'), ('bios', 'repetido.bin', 'psx')])
        self.assertEqual(rows[0]['bios']['version'], '0200EC20040614')

    def test_switch_keys_and_firmware(self):
        old, new = self.base / 'viejo', self.base / 'nuevo'
        for folder, text in ((old, 'master_key_05 = ' + '0' * 32), (new, 'master_key_12 = ' + '1' * 32)):
            folder.mkdir()
            (folder / 'prod.keys').write_text(text + '\n')
        (old / 'title.keys').write_text('0' * 32 + ' = ' + '2' * 32)
        for name in ('a' * 32 + '.cnmt.nca', 'b' * 32 + '.nca', 'otro.nca'):
            (new / name).write_bytes(b'nca')
        files = game_files.scan_switch(None, [old, new])
        self.assertEqual(sorted((system, path.parent.name, path.name) for system, path, _ in files.values()),
                         [('switchfw', 'nuevo', 'a' * 32 + '.cnmt.nca'), ('switchfw', 'nuevo', 'b' * 32 + '.nca'),
                          ('switchkeys', 'nuevo', 'prod.keys'), ('switchkeys', 'viejo', 'title.keys')])
        listed = json.dumps(game_files.catalogue(files))
        self.assertNotIn('1' * 32, listed)
        self.assertTrue(all(row['head'] == '' for row in json.loads(listed)['files']))
        self.assertEqual(game_files.scan_switch(None, [self.base]), {})

    def test_retroarch_consoles(self):
        (self.roms / 'genesis').mkdir()
        (self.roms / 'genesis' / 'Sonic.zip').write_bytes(b'PK')
        (self.roms / 'neogeo').mkdir()
        (self.roms / 'neogeo' / 'neogeo.zip').write_bytes(b'PK 000-lo.lo')
        rows = game_files.catalogue(game_files.scan(None, [self.roms]))['files']
        self.assertEqual([(row['system'], row['name'], row['head']) for row in rows if row['name'].endswith('.zip')],
                         [('megadrive', 'Sonic.zip', ''), ('neogeo', 'neogeo.zip', '')])
        cd = bytearray(128 * 1024)
        cd[0x100:0x104], cd[0x120:0x130], cd[0x1f0] = b'SEGA', b'MEGA-CD BOOT ROM', ord('E')
        folder = self.base / 'bios'
        folder.mkdir()
        (folder / 'cd.bin').write_bytes(cd)
        (folder / 'nada.pce').write_bytes(bytes(256 * 1024))
        rows = game_files.catalogue(game_files.scan_bios(None, [folder, self.roms / 'neogeo']))['files']
        self.assertEqual([row['bios'] for row in rows], [{'console': 'segacd', 'region': 'E'}, {'console': 'neogeo'}])

    def test_range(self):
        files = game_files.scan(None, [self.roms])
        identity = next(key for key, value in files.items() if value[1].name == self.game.name)
        self.assertEqual(game_files.part(files, {'id': identity, 'offset': 10, 'length': 5})[1:], (10, 5))
        for data in ({}, {'id': '../x', 'offset': 0, 'length': 1}, {'id': identity, 'offset': -1, 'length': 1},
                     {'id': identity, 'offset': 0, 'length': 2561}, {'id': identity, 'offset': True, 'length': 1}):
            with self.assertRaises(ValueError):
                game_files.part(files, data)

    @unittest.skipUnless(shutil.which('openssl'), 'requires OpenSSL for a temporary certificate')
    def test_network(self):
        receiver = Receiver(Store(self.base / 'library'), host='127.0.0.1')
        # The routes belong to the linked mode, whose fixed port may be in use by the app itself.
        receiver.persistent = True
        receiver.peer = 'a' * 64
        receiver.start()

        def request(target, data, token=receiver.peer):
            client = http.client.HTTPSConnection('127.0.0.1', receiver.server.server_port,
                                                 context=ssl._create_unverified_context(), timeout=5)
            try:
                client.request('POST', target, json.dumps(data), {'Authorization': 'Bearer ' + token})
                reply = client.getresponse()
                return reply.status, reply.read()
            finally:
                client.close()

        try:
            with mock.patch.object(game_files, 'roots', return_value=[self.roms]):
                self.assertEqual(request('/v1/game-files', {}, 'otro')[0], 403)
                status, body = request('/v1/game-files', {})
                self.assertEqual(status, 200)
                identity = next(row['id'] for row in json.loads(body)['files'] if row['system'] == 'ps2')
                self.assertEqual(request('/v1/game-file', {'id': identity, 'offset': 250, 'length': 10}),
                                 (200, self.game.read_bytes()[250:260]))
                self.assertEqual(request('/v1/game-file', {'id': identity, 'offset': 0, 'length': 10}, 'otro')[0], 403)
                self.assertEqual(request('/v1/game-file', {'id': 'x', 'offset': 0, 'length': 10})[0], 400)
        finally:
            receiver.close()


if __name__ == '__main__':
    unittest.main()
