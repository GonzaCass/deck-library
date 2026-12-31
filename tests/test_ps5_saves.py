"""Copies of the saved games of a PS5, by user, against the dictionary console of test_ps5."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ps5 import ROOT, FakeConsole, param

from deck_library import i18n, ports, ps5_saves, ps5_send, ui_tools
from deck_library.models import Store
from deck_library.ui_bridge import BridgeState, _localized, _localized_form

ANA, BRUNO, PNG = '1a2b3c4d', '1a2b3c4e', b'\x89PNG'


def database(create, insert, rows):
    with tempfile.TemporaryDirectory() as folder:
        base = sqlite3.connect(Path(folder, 'd.db'))
        base.executescript(create)
        base.executemany(insert, rows)
        base.commit()
        base.close()
        return Path(folder, 'd.db').read_bytes()


def savedata(rows):
    return database('CREATE TABLE savedata(title_id,dir_name,main_title,sub_title,detail,user_param,blocks,free_blocks,size_kib,system_blocks,mtime,account_id)',
                    "INSERT INTO savedata VALUES(?,?,?,'','',0,96,1,3072,0,?,'cuenta-privada')", rows)


def household():
    of = lambda user, rest: f'/user/home/{user}/{rest}'
    return {
        of(ANA, 'username.dat'): b'Ana\0\0', of(BRUNO, 'username.dat'): b'Bruno\0', of('1a2b3c4f', 'username.dat'): b'Sin partidas\0',
        of(ANA, 'savedata_prospero/PPSA00001/sdimg_UNO'): b'ana uno', of(ANA, 'savedata_prospero/PPSA00001/sdimg_sce_bu_UNO'): b'repetida',
        of(ANA, 'savedata_prospero/PPSA00001/sdimg_DOS'): b'ana dos', of(ANA, 'savedata_prospero/PPSA00001/sdimg_sce_bu_SOLA'): b'sin original',
        of(ANA, 'savedata_prospero/sce_backup/sdimg_X'): b'no', of(ANA, 'savedata_prospero_meta/user/PPSA00001/UNO_icon0.png'): PNG + b'dibujo',
        of(ANA, 'savedata_prospero_meta/user/PPSA00001/VIEJA_icon0.png'): PNG + b'el dibujo de otra',
        of(ANA, 'savedata/CUSA00002/sdimg_P4'): b'ana ps4', of(ANA, 'savedata/CUSA00002/P4.bin'): b'clave',
        of(BRUNO, 'savedata_prospero/PPSA00001/sdimg_UNO'): b'bruno uno',
        f'/system_data/savedata_prospero/{ANA}/db/user/savedata.db': savedata([('PPSA00001', 'UNO', 'Capítulo 1', '2026-01-02T10:00:00.00Z'), ('PPSA00001', 'DOS', 'Capítulo 2', '2026-01-03T10:00:00.00Z')]),
        '/system_data/priv/mms/app.db': database('CREATE TABLE tbl_contentinfo(titleId,titleName);CREATE TABLE tbl_iconinfo_0123(titleId,titleName)', 'INSERT INTO tbl_iconinfo_0123 VALUES(?,?)', [('PPSA00001', 'Aurora')]),
        '/data/homebrew/PPSA90001/sce_sys/param.json': param('Port'), '/data/homebrew/PPSA90001/userdata/save/user/a.sav': b'port',
        '/data/homebrew/PPSA90001/userdata/save/live_identity.bin': b'consola', '/data/homebrew/PPSA90001/game/save/no.sav': b'dato del juego', '/data/homebrew/PPSA90002/eboot.bin': b'x'}


class Ps5SavesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name, 'copias')
        self.console = FakeConsole(household())
        self.addCleanup(self.console.close)
        space = patch('deck_library.ps5_saves.RESERVE', 0)
        space.start()
        self.addCleanup(space.stop)

    def look(self):
        return {(user or 'homebrew', game.platform): game for user, _, games in ps5_saves.look(self.console.target) for game in games}

    def files(self, folder):
        return {path.relative_to(folder / 'archivos').as_posix(): path.read_bytes() for path in (folder / 'archivos').rglob('*') if path.is_file()}

    def test_each_user_has_their_own_saves(self):
        found = ps5_saves.look(self.console.target)
        self.assertEqual([(name, [(game.platform, game.name, game.saves) for game in games]) for _, name, games in found],
                         [('Ana', [('PS5', 'Aurora', 3), ('PS4', 'CUSA00002', 1)]), ('Bruno', [('PS5', 'Aurora', 1)]), ('', [('Homebrew', 'Port', 1)])])
        self.assertEqual(found[0][2][0].date, '2026-01-03T10:00:00.00Z')

    def test_a_copy_is_complete_private_and_read_only_for_the_console(self):
        found = self.look()
        for game in found.values():
            self.assertEqual(ps5_saves.state(self.root, game), 'none')
            self.assertTrue(ps5_saves.backup(self.console.target, self.root, game))
            self.assertEqual(ps5_saves.state(self.root, game), 'current')
        ana, bruno, port = (ps5_saves.copies(self.root, found[key])[0] for key in ((ANA, 'PS5'), (BRUNO, 'PS5'), ('homebrew', 'Homebrew')))
        self.assertEqual(self.files(ana[0]), {'partidas/sdimg_UNO': b'ana uno', 'partidas/sdimg_DOS': b'ana dos', 'partidas/sdimg_sce_bu_SOLA': b'sin original', 'iconos/UNO_icon0.png': PNG + b'dibujo'})
        self.assertEqual(self.files(bruno[0]), {'partidas/sdimg_UNO': b'bruno uno'})
        self.assertEqual(self.files(port[0]), {'partidas/userdata/save/user/a.sav': b'port'})
        self.assertEqual((ana[1]['user']['name'], len(ana[1]['saves'])), ('Ana', 2))
        self.assertNotIn('cuenta-privada', json.dumps(ana[1]))
        self.assertFalse([line for line in self.console.commands if line.split(' ')[0] in ('STOR', 'MKD', 'DELE', 'RMD', 'RNFR', 'RNTO')])

    def test_only_what_changed_is_read_again(self):
        game = self.look()[ANA, 'PS5']
        ps5_saves.backup(self.console.target, self.root, game)
        self.console.files[f'/user/home/{ANA}/savedata_prospero/PPSA00001/sdimg_DOS'] = b'ana dos y medio'
        self.console.commands.clear()
        self.assertTrue(ps5_saves.backup(self.console.target, self.root, game))
        self.assertEqual([line.rsplit('/', 1)[1] for line in self.console.commands if line.startswith('RETR') and ('sdimg_' in line or 'icon0' in line)], ['sdimg_DOS'])
        new, old = (self.files(folder) for folder, _ in ps5_saves.copies(self.root, game))
        self.assertEqual((new['partidas/sdimg_DOS'], old['partidas/sdimg_DOS'], new['partidas/sdimg_UNO']), (b'ana dos y medio', b'ana dos', b'ana uno'))
        self.assertFalse(ps5_saves.backup(self.console.target, self.root, game))
        self.assertEqual(len(ps5_saves.copies(self.root, game)), 2)

    def test_nothing_is_left_half_copied(self):
        game, cancel = self.look()[ANA, 'PS5'], threading.Event()
        path = f'/user/home/{ANA}/savedata_prospero/PPSA00001/sdimg_UNO'
        empty = lambda: self.assertEqual(list((self.root / game.key).glob('*')) + list((self.root / game.key).glob('.*')), [])
        original, calls = ps5_saves._files, []

        def later(console, which):
            calls.append(1)
            if len(calls) == 2:
                self.console.files[path] = b'otra partida'
            return original(console, which)
        with patch('deck_library.ps5_saves._files', later), self.assertRaisesRegex(ValueError, 'cambió'):
            ps5_saves.backup(self.console.target, self.root, game)
        empty()
        cancel.set()
        with self.assertRaises(ports.Cancelled):
            ps5_saves.backup(self.console.target, self.root, game, cancel=cancel)
        empty()
        with patch('deck_library.ps5_saves.RESERVE', 2 ** 62), self.assertRaises(ps5_saves.NoSpace):
            ps5_saves.backup(self.console.target, self.root, game)
        empty()

    def test_page(self):
        with tempfile.TemporaryDirectory() as folder:
            state = BridgeState(Store(Path(folder)), ROOT)
            state.ps5_found = {'emulators': [], 'ports': [], 'suggested': [], 'needs': [], 'target': self.console.target, 'address': '192.168.1.30'}
            page = lambda values=None: ui_tools.form(state, 'ps5-saves', '', values)
            c = lambda values=None: ui_tools.Context(state, 'ps5', '', values)
            run = lambda name, values=None: ui_tools.TOOLS['ps5-saves'].run(c(values), name, lambda text: None, None)
            self.assertEqual([item['id'] for item in page()['actions']], ['look'])
            run('look')
            built = page()
            pills = next(item for item in built['fields'] if item['type'] == 'pills')
            self.assertEqual([option['label'] for option in pills['options']], ['Ana (2)', 'Bruno (1)', 'Homebrews (1)'])
            checks = next(item for item in built['fields'] if item['type'] == 'checks')
            self.assertEqual(checks['options'][0]['label'], 'Aurora')
            self.assertTrue(checks['options'][0]['icon'].endswith('.png'))
            with self.assertRaisesRegex(ValueError, 'Marcar primero'):
                run('picked', {'user': ANA})
            self.assertIn('1 de 1', run('picked', {'user': ANA, f'saves-{ANA}': [checks['options'][0]['id']]})['message'])
            self.assertIn('1 de 1', run('all', {'user': BRUNO})['message'])
            self.assertFalse([item for item in page({'user': BRUNO})['fields'] if item['type'] == 'checks'])
            kept = next(item for item in page({'user': ANA})['fields'] if item['type'] == 'rows' and item['rows'] and item['rows'][0]['actions'][0]['id'].startswith('open:'))
            self.assertTrue(kept['rows'][0]['ok'])
            self.addCleanup(i18n.set_language, i18n.language())
            i18n.set_language('en')
            english = json.dumps(_localized(_localized_form(page({"user": ANA}))), ensure_ascii=False)
            self.assertNotRegex(english, 'Copia|Partidas|Cambió|guarda')


if __name__ == '__main__':
    unittest.main()
