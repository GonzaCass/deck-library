"""The LAN receiver checks the pairing code and safely resumes partial content."""
import hashlib
import http.client
import json
from pathlib import Path
import shutil
import ssl
import tempfile
import time
import unittest

from deck_library.lan_transfer import Receiver
from deck_library.models import Store

APP = b'\x7fELF\x02\x01\x01\0AI\x02\0\0\0\0\0\x03\0\x3e\0' + b'demo'
NUP = b'NUP\x01' + b'\x00' * 40


@unittest.skipUnless(shutil.which('openssl'), 'requires OpenSSL for a temporary certificate')
class LanTransferTests(unittest.TestCase):
    def test_authentication_and_resume(self):
        with tempfile.TemporaryDirectory() as workspace:
            store = Store(Path(workspace) / 'library')
            completed = []
            receiver = Receiver(store, host='127.0.0.1', completed=completed.append).start()

            def connection():
                return http.client.HTTPSConnection('127.0.0.1', receiver.server.server_port,
                                                   context=ssl._create_unverified_context(), timeout=5)

            def request(method, target, body=b'', token=receiver.token, headers=None):
                with self.subTest(target=target):
                    client = connection()
                    try:
                        client.request(method, target, body, {'Authorization': 'Bearer '+token, **(headers or {})})
                        reply = client.getresponse()
                        return reply.status, json.loads(reply.read())
                    finally:
                        client.close()

            def descriptor(kind, payload):
                digest = hashlib.sha256(payload).hexdigest()
                name = f'liftoff-0.1.7.3-{digest[:16]}.AppImage' if kind == 'app' else f'orbitals-{digest[:16]}.nup'
                return {'file':name,'bytes':len(payload),'sha256':digest}

            manifest = {'schema':1,'game':'orbitals','version':'0.1.7.3',
                        'app':descriptor('app',APP),'nup':descriptor('nup',NUP)}
            data = json.dumps(manifest).encode()
            try:
                self.assertEqual(request('POST','/v1/hello',token='invalid')[0],403)
                self.assertEqual(request('POST','/v1/hello'),(200,{'schema':1}))
                self.assertEqual(request('POST','/v1/begin',data),(200,{'offsets':{'app':0,'nup':0}}))
                self.assertEqual(request('PUT','/v1/app',APP,headers={'X-Deck-Offset':'0'})[0],200)
                partial = receiver.destination / ('.'+manifest['nup']['file']+'.part')
                interrupted = connection()
                interrupted.putrequest('PUT','/v1/nup')
                interrupted.putheader('Authorization','Bearer '+receiver.token)
                interrupted.putheader('X-Deck-Offset','0')
                interrupted.putheader('Content-Length',str(len(NUP)))
                interrupted.endheaders()
                interrupted.send(NUP[:12])
                for _ in range(100):
                    if partial.is_file():break
                    time.sleep(.01)
                interrupted.close()
                with receiver.lock:
                    self.assertEqual(partial.read_bytes(),NUP[:12])
                self.assertEqual(request('POST','/v1/begin',data),(200,{'offsets':{'app':len(APP),'nup':12}}))
                self.assertEqual(request('PUT','/v1/nup',NUP[12:],headers={'X-Deck-Offset':'12'})[0],200)
                self.assertEqual(request('POST','/v1/finish'),(200,{'imported':True}))
                self.assertEqual(len(store.load()),1)
                self.assertEqual((receiver.destination / manifest['nup']['file']).read_bytes(),NUP)
            finally:
                receiver.close()
