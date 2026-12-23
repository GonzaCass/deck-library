import json
import pathlib
import tempfile
import threading
import unittest
import urllib.request

from deck_library import ports, ui_bridge
from deck_library.models import Store


class UiBridgeAndCatalogTests(unittest.TestCase):
    def test_switch2_and_gtavi_ports_are_in_builtin_and_bundled_catalog(self):
        repos = {item['repository'].lower() for item in ports.BUILTIN}
        for expected in (
            'web/longshot',
            'lucas-blip-png/dkb-pc-recomp',
            'adriadam10/mkw-recomp',
            'dittobyte/recompia',
            'dimi-sama/orbitalspcrecomp',
            'linuxopt/mp4-recomp',
            'tangerineturtle1/nx2navi',
            'itsnotrexed/hookshot',
            'zortos293/xsemu',
            'unkn0wnali4n/toot-r',
            'sts78721/wildwinds',
            'nyx2sw/xc2recomp',
            'luckyhead11/vicelauncher',
            'iskuffed/leek-launcher',
        ):
            self.assertIn(expected, repos)

        self.assertEqual(ports.platform_for('Nintendo Switch 2'), 'Switch 2')
        self.assertEqual(ports.platform_for('Xbox Series'), 'Xbox Series')

        root = pathlib.Path(__file__).resolve().parent.parent
        catalog = ui_bridge._load_catalog(root)
        s2 = [c for c in catalog if c.get('platform') == 'Switch 2']
        self.assertGreaterEqual(len(s2), 35)
        self.assertTrue(any(c['repository'].lower() == 'zortos293/xsemu' for c in catalog))

    def test_bridge_state_profile_favorite_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(pathlib.Path(tmp) / 'store')
            root = pathlib.Path(__file__).resolve().parent.parent
            state = ui_bridge.BridgeState(store, root, demo=True)
            lib = state.library()
            self.assertGreaterEqual(len(lib), 6)
            gid = lib[0]['id']

            res = state.set_profile(gid, 'quality')
            self.assertEqual(res['profile'], 'quality')

            fav = state.toggle_favorite(gid)
            self.assertIsInstance(fav['favorite'], bool)

            prefs = ui_bridge._save_prefs(store, {'sounds': False, 'language': 'en', 'sound_volume': 0.5})
            self.assertEqual((prefs['sounds'], prefs['language'], prefs['sound_volume']), (False, 'en', 0.5))

    def test_the_language_follows_the_system_until_one_is_chosen(self):
        import os
        from unittest.mock import patch
        clean = {k: '' for k in ('DECK_LIBRARY_LANG', 'LC_ALL', 'LC_MESSAGES', 'LANGUAGE')}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(pathlib.Path(tmp) / 'store')
            with patch.dict(os.environ, {**clean, 'LANG': 'en_US.UTF-8'}):
                self.assertEqual(ui_bridge._load_prefs(store)['language'], 'en')
            with patch.dict(os.environ, {**clean, 'LANG': 'es_AR.UTF-8'}):
                self.assertEqual(ui_bridge._load_prefs(store)['language'], 'es')
                ui_bridge._save_prefs(store, {'language': 'en'})
                self.assertEqual(ui_bridge._load_prefs(store)['language'], 'en')

    def test_the_bridge_ends_when_its_window_is_killed(self):
        import os, signal, subprocess, sys, time
        app = pathlib.Path(__file__).resolve().parent.parent / 'app.py'
        with tempfile.TemporaryDirectory() as tmp:
            code = ('import subprocess,sys,time;p=subprocess.Popen([sys.executable,sys.argv[1],"bridge","--updates","--demo","--data-dir",sys.argv[2]],'
                    'stdout=subprocess.PIPE,text=True);print(p.stdout.readline(),p.pid,flush=True);time.sleep(60)')
            window = subprocess.Popen([sys.executable, '-c', code, str(app), tmp + '/store'], stdout=subprocess.PIPE, text=True, env={**os.environ, 'HOME': tmp})
            self.assertIn('token', window.stdout.readline())
            bridge = int(window.stdout.readline())
            window.send_signal(signal.SIGKILL); window.wait(); window.stdout.close()

            def running():
                try:
                    return 'State:\tZ' not in pathlib.Path(f'/proc/{bridge}/status').read_text()
                except OSError:
                    return False
            deadline = time.time() + 10
            while running() and time.time() < deadline:
                time.sleep(0.2)
            self.assertFalse(running())

    def test_games_received_from_the_pc_are_listed_and_copies_of_the_app_are_not(self):
        from deck_library.models import Entry
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(pathlib.Path(tmp))
            sources = {
                'Tekken 3': '/home/deck/DeckLibrary/roms/psx/Tekken 3-9cbb/Tekken 3.chd',
                'Celeste': '/run/media/deck/SD/DeckLibrary/ports/Celeste-12ab/start.sh',
                'Orbitals': '/home/deck/DeckLibrary/Recibidos-de-Deckstop/orbitals/run.sh',
                'Codex': '/home/deck/Applications/DeckLibrary/app.py',
                'Codex 2': '/home/deck/deck-library-dev/launch.sh',
            }
            store.save([Entry(name, ['/bin/true', name], 'custom', 'Linux', source, '') for name, source in sources.items()])
            names = {game['name'] for game in ui_bridge.BridgeState(store, pathlib.Path(ui_bridge.__file__).parent.parent).library()}
            self.assertEqual(names, {'Tekken 3', 'Celeste', 'Orbitals'})


if __name__ == '__main__':
    unittest.main()
