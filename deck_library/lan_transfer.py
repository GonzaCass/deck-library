"""Private, user-started LAN receiver for a single port transfer."""
import base64
import fcntl
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from urllib.parse import unquote
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

from .pc_transfer import BLOCK, check_header, previous_entry, register_bundle, transfer_destination, validate_manifest
from .models import atomic_json
from . import sync_data, sync_folders

LAN_RANGES = tuple(map(ipaddress.ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8')))
PAIRING_SECONDS = 600


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect(('192.0.2.1', 9))  # routing lookup; no datagram is sent
        address = route.getsockname()[0]
    if not any(ipaddress.ip_address(address) in network for network in LAN_RANGES[:-1]):
        raise ValueError('Conectar la Steam Deck a una red local IPv4.')
    return address


class Server(ThreadingHTTPServer):
    def handle_error(self, request, address):
        if not isinstance(sys.exception(), OSError):
            super().handle_error(request, address)

    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(20)
        return raw, address

    def process_request_thread(self, request, address):
        try:
            with self.context.wrap_socket(request, server_side=True) as secure:
                super().process_request_thread(secure, address)
        except OSError:
            request.close()


class Receiver:
    def __init__(self, store, host=None, progress=lambda done, total: None, completed=lambda entry: None, persistent=False, game_action=None, synced=lambda result: None):
        self.store = store
        self.address = host or local_ip()
        if not any(ipaddress.ip_address(self.address) in network for network in LAN_RANGES):
            raise ValueError('Conectar la Steam Deck a una red local IPv4.')
        self.destination = transfer_destination(store)
        self.progress = progress
        self.completed = completed
        self.synced = synced
        self.game_action = game_action
        self.persistent = persistent
        self.device = store.root / 'deckstop-link'
        self.desktop_catalog = []
        self.jobs = []
        self.desktop_search = ''
        self.results = []
        self.game_files = {}
        self.pair_until = 0
        self.token = secrets.token_hex(6)
        self.last = time.monotonic()
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.upload = None
        self.document = None
        self.verified = set()
        self.socket = None
        self._guard = (self.destination / '.lan.lock').open('a')
        server = None
        try:
            fcntl.flock(self._guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with tempfile.TemporaryDirectory() as scratch:
                workspace = self.device if persistent else Path(scratch)
                workspace.mkdir(mode=0o700,parents=True,exist_ok=True)
                cert = Path(workspace) / 'cert.pem'
                key = Path(workspace) / 'key.pem'
                if not (cert.is_file() and key.is_file()):
                    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256',
                                '-nodes', '-keyout', str(key), '-out', str(cert), '-days', '3650' if persistent else '1', '-subj',
                                '/CN=Deck Library LAN'], check=True, timeout=10, capture_output=True)
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                context.load_cert_chain(cert, key)
                fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()[:16]
            self.pin = fingerprint
            record=self.device/'peer.json'
            self.peer=json.loads(record.read_text()).get('token','') if persistent and record.is_file() else ''
            server = Server((self.address, 38241 if persistent else 0), Handler)
            server.context = context
            server.receiver = self
            self.server = server
            self.code = f'{fingerprint}-{self.token}'
            self.endpoint = f'{self.address}:{server.server_port}'
        except (OSError, subprocess.SubprocessError):
            if server:
                server.server_close()
            self._guard.close()
            raise ValueError('No se pudo abrir la recepción por red. Revisar la red local y OpenSSL.') from None

    def start(self):
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval':.25}, daemon=True).start()
        if not self.persistent:
            threading.Thread(target=self.expire, daemon=True).start()
        return self

    def open_pairing(self):
        self.token=secrets.token_hex(6)
        self.pair_until=time.monotonic()+PAIRING_SECONDS
        return f'{self.pin}-{self.token}'

    def authenticate(self, provided, pairing=False):
        if not self.persistent:
            token=self.token
        elif pairing and time.monotonic()<self.pair_until:
            token=self.token
        elif pairing:
            token=''
        else:
            token=self.peer
        return bool(token) and hmac.compare_digest(provided.encode(),('Bearer '+token).encode())

    def pair(self):
        if time.monotonic()>=self.pair_until:
            raise ValueError('El código de vinculación no coincide.')
        token=secrets.token_hex(32)
        atomic_json(self.device/'peer.json',{'token':token})
        self.peer=token
        self.pair_until=0
        self.desktop_catalog=[]
        self.jobs=[]
        return {'token':token}

    def revoke(self):
        self.peer=''
        self.pair_until=0
        (self.device/'peer.json').unlink(missing_ok=True)
        self.desktop_catalog=[]
        self.jobs=[]

    def cycle(self, data):
        from . import deck_game_sync
        from .installations import settings
        supplied=data.get('catalog')
        if isinstance(supplied,list):
            self.desktop_catalog=[{**{key:str(entry.get(key,''))[:160] for key in ('id','name','platform','kind')},'transfer':entry.get('transfer') is True}
                                  for entry in supplied[:120] if isinstance(entry,dict)]
        result=data.get('result')
        if isinstance(result,str):
            self.results=(self.results+[result[:200]])[-5:]
        tasks,self.jobs=self.jobs,[]
        query=str(data.get('search',''))[:100].casefold()
        offset=data.get('offset',0)
        offset=max(0,min(offset,1000000)) if type(offset) is int else 0
        library=self.store.load()
        console=data.get('console','')
        console=console if isinstance(console,str) else ''
        consoles=sorted({entry.platform for entry in library if entry.platform},key=str.casefold)
        favorites=set(settings(self.store).get('favorites',[]))
        entries=sorted((entry for entry in library if query in entry.name.casefold() and (not console or entry.platform==console)),key=lambda entry:entry.name.casefold())
        from .sync_folders import folders
        from . import ecosystem
        shared=folders(self.store)
        labels={entry.metadata['deckstop_sync_alias']:entry.name for entry in library if entry.metadata.get('deckstop_sync_alias') in shared}
        eco=ecosystem.build_ecosystem_summary(self.store,include_counts=False)
        return {'catalog':[{'id':entry.id,'name':entry.name[:160],'platform':entry.platform[:60],
                            'kind':entry.kind[:30],'favorite':entry.id in favorites}
                           for entry in entries[offset:offset+60]],'total':len(entries),'jobs':tasks,
                'libraryTotal':len(library),'consoles':consoles,'workspace':True,'gameTransfer':True,'mirrorSync':True,'gameFiles':True,'search':self.desktop_search,
                'activeGames':deck_game_sync.active(self.store),'saveRequests':deck_game_sync.collect(self.store),
                'received':self.received_folders(),'folders':sorted(shared),'folderPaths':shared,'folderLabels':labels,
                'storage':eco['storage'],'ecosystem':eco}

    def workspace(self, data):
        from . import deck_workspace
        return deck_workspace.command(self.store,data,self.game_action)

    def shared_games(self):
        from . import game_files
        self.game_files = {**game_files.scan(self.store), **game_files.scan_bios(self.store), **game_files.scan_switch(self.store)}
        return game_files.catalogue(self.game_files)

    def received_folders(self):
        from .received_folders import list_received
        return list_received()

    def state(self, data):
        if data.get('kind')=='folder':
            from hashlib import sha256
            from . import deck_game_sync
            if data.get('folder') in deck_game_sync.active(self.store):
                raise ValueError('Cerrar el juego en la Steam Deck antes de sincronizar.')
            directory=sync_folders.directory(self.store,data.get('folder'))
            identity=sha256((self.peer+'\0'+str(directory)).encode()).hexdigest()
            if data.get('action')=='write':
                if data.get('identity',identity)!=identity:
                    raise ValueError('La carpeta de sincronización cambió de ubicación.')
                return sync_folders.apply(self.store,data.get('folder'),data.get('data'),data.get('revision'),sync_data.revision)
            snapshot=sync_folders.snapshot(self.store,data.get('folder'))
            return {'data':snapshot,'revision':sync_data.revision(snapshot),'identity':identity}
        if data.get('kind') not in ('saves','configs'):
            raise ValueError('Tipo de sincronización no admitido.')
        if data.get('action')=='write':
            return sync_data.apply_snapshot(self.store,data['kind'],data.get('data'),data.get('revision'))
        snapshot=sync_data.snapshot(self.store,data['kind'])
        return {'data':snapshot,'revision':sync_data.revision(snapshot)}

    def expire(self):
        while not self.closed.wait(2):
            if self.socket is None and time.monotonic() - self.last > PAIRING_SECONDS:
                self.close()

    def close(self):
        if self.closed.is_set():
            return
        self.closed.set()
        if self.socket is not None:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.server.shutdown()
        self.server.server_close()
        with self.lock:
            self._guard.close()

    def path_for(self, key, staged=False):
        name, size, digest = self.upload[1][key]
        return self.destination / (('.' + name + '.part') if staged else name), size, digest

    @staticmethod
    def size_of(path):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('La ubicación de destino no es un archivo normal.')
        return path.stat().st_size if path.exists() else 0

    def begin(self, document):
        version, parts = validate_manifest(document)
        previous_entry(self.store, version)
        if document != self.document:
            self.verified.clear()
        self.document = document
        self.upload = version, parts
        offsets = {}
        for key in parts:
            final, size, _ = self.path_for(key)
            partial, _, _ = self.path_for(key, staged=True)
            offsets[key] = self.size_of(final) if final.exists() else self.size_of(partial)
            if offsets[key] > size or (final.exists() and offsets[key] != size):
                raise ValueError('La copia existente no coincide con la transferencia.')
        space = sum(parts[key][1] - offset for key, offset in offsets.items())
        if shutil.disk_usage(self.destination).free < space:
            raise ValueError('No hay suficiente espacio libre para importar Orbitals.')
        return {'offsets': offsets}

    def receive(self, key, offset, length, source):
        if self.upload is None:
            raise ValueError('Iniciar el envío desde el PC.')
        target, size, expected = self.path_for(key)
        temp, _, _ = self.path_for(key, staged=True)
        if target.exists() or self.size_of(temp) != offset or offset + length != size or length <= 0:
            raise ValueError('La transferencia cambió. Volver a iniciar el envío.')
        done = offset
        start = self.upload[1]['app'][1] if key == 'nup' else 0
        total = sum(item[1] for item in self.upload[1].values())
        last = 0
        with temp.open('ab') as output:
            while done < size and not self.closed.is_set():
                chunk = source.read1(min(BLOCK, size - done))
                if not chunk:
                    raise ConnectionError()
                output.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last > .3 or done == size:
                    self.progress(start + done, total)
                    last = now
        if done != size:
            raise ConnectionError()
        self.verify(temp, key, expected, partial=True)
        os.link(temp, target)
        temp.unlink()
        self.verified.add(key)
        return {}

    def verify(self, path, key, expected, partial=False):
        try:
            check_header(path, key)
            with path.open('rb') as handle:
                digest = hashlib.file_digest(handle, 'sha256').hexdigest()
            if digest != expected:
                raise ValueError('El SHA-256 no coincide. Revisar la copia de transferencia.')
        except ValueError:
            if partial:
                path.unlink(missing_ok=True)
            raise

    def finish(self):
        if self.upload is None:
            raise ValueError('Iniciar el envío desde el PC.')
        files = {}
        for key in self.upload[1]:
            target, size, expected = self.path_for(key)
            partial, _, _ = self.path_for(key, staged=True)
            if not target.exists() and self.size_of(partial) == size:
                self.verify(partial, key, expected, partial=True)
                os.link(partial, target)
                partial.unlink()
                self.verified.add(key)
            if self.size_of(target) != size:
                raise ValueError('Faltan archivos en el paquete de transferencia.')
            if key not in self.verified:
                self.verify(target, key, expected)
                self.verified.add(key)
            files[key] = target
        entry = register_bundle(self.store, self.upload[0], files['app'], files['nup'])
        return entry


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def reply(self, status, value):
        payload = json.dumps(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Connection','close')
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True

    def handle_transfer(self, method):
        receiver = self.server.receiver
        address = ipaddress.ip_address(self.client_address[0])
        if not any(address in network for network in LAN_RANGES) or receiver.closed.is_set() or not receiver.authenticate(
                self.headers.get('Authorization', ''),pairing=self.path=='/v1/pair'):
            self.reply(403, {'error':'El código de vinculación no coincide.'})
            return
        if not receiver.lock.acquire(blocking=False):
            self.reply(409, {'error':'Ya hay una transferencia en curso.'})
            return
        receiver.socket = self.connection
        entry = None
        sending = False
        try:
            if self.headers.get('Transfer-Encoding'):
                raise ValueError('La solicitud de transferencia no es válida.')
            if method=='POST' and receiver.persistent and self.path in ('/v1/pair','/v1/cycle','/v1/state','/v1/unlink','/v1/workspace','/v1/sync-plan'):
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=(48 if self.path=='/v1/state' else 8)*1024**2:
                    raise ValueError('La solicitud de transferencia no es válida.')
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict):
                    raise ValueError('La solicitud de transferencia no es válida.')
                if self.path=='/v1/sync-plan':
                    from . import ecosystem
                    result=ecosystem.preflight_sync_plan(receiver.store,data)
                else:
                    result={'/v1/pair':lambda:receiver.pair(),'/v1/cycle':lambda:receiver.cycle(data),
                            '/v1/state':lambda:receiver.state(data),'/v1/workspace':lambda:receiver.workspace(data),
                            '/v1/unlink':lambda:(receiver.revoke(),{})[1]}[self.path]()
            elif receiver.persistent and method=='PUT' and self.path=='/v1/sync-bundle':
                from . import ecosystem
                raw_meta=self.headers.get('X-Deck-Sync','')
                if not 0<len(raw_meta)<=8192:
                    raise ValueError('Faltan los metadatos del paquete de sincronización.')
                meta=json.loads(base64.b64decode(raw_meta+'='*(-len(raw_meta)%4),altchars=b'-_',validate=True))
                result=ecosystem.receive_sync_bundle(receiver.store,meta,int(self.headers.get('Content-Length','0')),self.rfile)
                receiver.synced(result)
            elif receiver.persistent and method=='PUT' and self.path.startswith('/v1/folder/'):
                from .received_folders import receive
                result=receive(unquote(self.path.removeprefix('/v1/folder/')),int(self.headers.get('Content-Length','0')),self.rfile)
            elif receiver.persistent and method=='PUT' and self.path=='/v1/game':
                from .deck_game_import import receive_game
                metadata=self.headers.get('X-Deck-Game','')
                if not 0<len(metadata)<=8192:raise ValueError('La ficha del juego no es válida.')
                manifest=json.loads(base64.b64decode(metadata+'='*(-len(metadata)%4),altchars=b'-_',validate=True))
                result,entry=receive_game(receiver.store,manifest,int(self.headers.get('Content-Length','0')),self.rfile)
            elif receiver.persistent and method=='POST' and self.path=='/v1/game-files':
                result=receiver.shared_games()
            elif receiver.persistent and method=='POST' and self.path=='/v1/game-file':
                from . import game_files
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=4096:
                    raise ValueError('La solicitud de transferencia no es válida.')
                data=json.loads(self.rfile.read(length))
                path,offset,length=game_files.part(receiver.game_files,data if isinstance(data,dict) else {})
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Length',str(length))
                self.send_header('Connection','close')
                self.end_headers()
                self.close_connection=True
                sending=True
                game_files.copy(path,offset,length,self.wfile)
                return
            elif self.path == '/v1/hello' and method == 'POST':
                result = {'schema': 1}
            elif self.path == '/v1/begin' and method == 'POST':
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 16384:
                    raise ValueError('La solicitud de transferencia no es válida.')
                result = receiver.begin(json.loads(self.rfile.read(length)))
            elif self.path in ('/v1/app', '/v1/nup') and method == 'PUT':
                result = receiver.receive(self.path[4:], int(self.headers.get('X-Deck-Offset', '-1')),
                                          int(self.headers.get('Content-Length', '0')), self.rfile)
            elif self.path == '/v1/finish' and method == 'POST':
                entry = receiver.finish()
                result = {'imported': True}
            else:
                self.reply(404, {'error':'La solicitud de transferencia no es válida.'})
                return
            self.reply(200, result)
        except (ConnectionError, TimeoutError):
            return
        except (OSError, ValueError) as error:
            if sending:
                return  # the PC sees a short reply; an error message would end up inside the game
            value = str(error) if isinstance(error, ValueError) else 'No se pudo guardar la transferencia.'
            self.reply(400, {'error':value})
        finally:
            receiver.last = time.monotonic()
            receiver.socket = None
            receiver.lock.release()
            if entry is not None:
                receiver.completed(entry)

    def do_POST(self):
        self.handle_transfer('POST')

    def do_PUT(self):
        self.handle_transfer('PUT')
