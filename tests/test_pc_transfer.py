import hashlib
import json
import pathlib
import tempfile
import unittest

from deck_library.models import Store
from deck_library.pc_transfer import MANIFEST, import_bundle

APP = b'\x7fELF\x02\x01\x01\0AI\x02\0\0\0\0\0\x03\0\x3e\0' + b'demo'
NUP = b'NUP\x01' + b'\x00' * 40


class PCTransferTests(unittest.TestCase):
    def bundle(self, folder, version, app=APP):
        folder.mkdir(exist_ok=True)
        manifest = {'schema':1,'game':'orbitals','version':version}
        for key, content in (('app',app),('nup',NUP)):
            digest = hashlib.sha256(content).hexdigest()
            name = f'liftoff-{version}-{digest[:16]}.AppImage' if key == 'app' else f'orbitals-{digest[:16]}.nup'
            (folder / name).write_bytes(content)
            manifest[key] = {'file':name,'bytes':len(content),'sha256':digest}
        (folder / MANIFEST).write_text(json.dumps(manifest))
        return folder / MANIFEST

    def test_import_keeps_one_game_and_preserves_the_linux_profile(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            store = Store(root / 'library')
            first = import_bundle(self.bundle(root / 'transfer','0.1.7.3'),store)
            profile = pathlib.Path(first.command[-1]) / 'launcher.json'
            data = json.loads(profile.read_text())
            self.assertEqual(data['profiles'], {})
            self.assertEqual(data['source_kind'], 'nup')
            self.assertEqual(pathlib.Path(data['source']).read_bytes(), NUP)
            data['active']='test-profile'
            data['profiles']={'test-profile':{'name':'Mine'}}
            profile.write_text(json.dumps(data))
            second = import_bundle(self.bundle(root / 'transfer','0.1.7.4',APP+b'update'),store)
            self.assertEqual(first.id,second.id)
            self.assertEqual(len(store.load()),1)
            self.assertIn('0.1.7.4',second.command[0])
            self.assertEqual(json.loads(profile.read_text()),data)
            self.assertEqual(len(list(profile.parent.parent.glob('*.nup'))),1)

    def test_tamper_and_outside_filenames_never_register_a_port(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            store = Store(root / 'library')
            manifest = self.bundle(root / 'transfer','0.1.7.3')
            data = json.loads(manifest.read_text())
            file = manifest.parent / data['nup']['file']
            file.write_bytes(NUP[:-1]+b'1')
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                import_bundle(manifest,store)
            self.assertEqual(store.load(),[])
            data['nup']['file']='../original.nup'
            manifest.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                import_bundle(manifest,store)
            self.assertEqual(store.load(),[])
