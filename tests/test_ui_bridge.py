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
        ):
            self.assertIn(expected, repos)

        self.assertEqual(ports.platform_for('Nintendo Switch 2'), 'Switch 2')
        self.assertEqual(ports.platform_for('Xbox Series'), 'Xbox Series')

        root = pathlib.Path(__file__).resolve().parent.parent
        catalog = ui_bridge._load_catalog(root)
        s2 = [c for c in catalog if c.get('platform') == 'Switch 2']
        self.assertGreaterEqual(len(s2), 20)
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


if __name__ == '__main__':
    unittest.main()
