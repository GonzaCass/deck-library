"""Updating homebrew apps and payloads, against the dictionary console of test_ps5, and the pages they serve."""
import hashlib
import io
import json
import re
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from test_ps5 import ROOT, FakeConsole

from deck_library import ports, ps5_catalog, ps5_sites, ps5_updates, ui_tools
from deck_library.models import Store
from deck_library.ui_bridge import BridgeState, _localized_form

HOME, PAYLOADS = '/data/homebrew/', '/data/pldmgr/payloads/'
LIST = 'https://lista.example/payloads.json'
ELF = b'\x7fELF'


def package(files, title='PPSA90001', root='PPSA90001/', content='01.000.000'):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr(root + 'sce_sys/param.json', json.dumps({'titleId': title, 'contentVersion': content, 'localizedParameters': {'defaultLanguage': 'es', 'es': {'titleName': 'Juego'}}}))
        for name, body in {'eboot.bin': b'nuevo', **files}.items():
            archive.writestr(root + name, body)
    return data.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Ps5UpdatesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        base = HOME + 'PPSA90001/'
        meta = {'schema': 2, 'kind': 'repo', 'id': 'ftp', 'name': 'ftp', 'filename': 'ftp_v1.elf', 'version': 'v1.9', 'checksum': 'x', 'source_url': LIST}
        self.console = FakeConsole({
            base + 'eboot.bin': b'viejo', base + 'data/a.bin': b'a1', base + 'saves/uno.sav': b'partida', base + 'config.ini': b'mio', base + 'payloads/extra.elf': ELF + b'1',
            base + 'sce_sys/param.json': json.dumps({'titleId': 'PPSA90001', 'contentVersion': '01.000.000', 'localizedParameters': {'defaultLanguage': 'es', 'es': {'titleName': 'Juego'}}}).encode(),
            base + 'recompstore-install.json': json.dumps({'version': 'v1.0-port.9', 'source': 'github:alguien/juego'}).encode(),
            HOME + 'PPSA90002/eboot.bin': b'x', '/data/deckstop/.x': b'',
            PAYLOADS + 'repo/ftp@1/ftp_v1.elf': ELF + b'ftp1', PAYLOADS + 'repo/ftp@1/meta.json': json.dumps(meta).encode(),
            PAYLOADS + 'local/kstuff/kstuff.elf': ELF + b'k', PAYLOADS + 'local/kstuff/meta.json': b'{"kind": "local", "filename": "kstuff.elf"}',
            PAYLOADS + 'local/extra/extra.elf': ELF + b'1', PAYLOADS + 'local/extra/meta.json': b'{"kind": "local", "filename": "extra.elf"}'})
        self.addCleanup(self.console.close)
        self.zip = package({'data/a.bin': b'a2', 'data/b.bin': b'b', 'saves/uno.sav': b'vacia', 'config.ini': b'de fabrica', 'payloads/extra.elf': ELF + b'2'})
        self.elf, self.feed, self.digest = ELF + b'ftp2', ['v1.0-port.10', 'v1.0-port.9'], None
        self.asked, self.listed = [], None
        for target, value in (('deck_library.ports.download', self.download), ('deck_library.ps5_updates.updates.fetch', self.fetch)):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch(self, url, *_):
        self.asked.append(url)
        if url.startswith(ps5_updates.APPS):
            if self.listed is None:
                raise OSError('sin catálogo')
            return json.dumps({'apps': [self.listed]} if url.endswith('index.json') else self.listed).encode()
        if url == LIST:
            return json.dumps({'payloads': [{'id': 'ftp', 'name': 'ftp', 'filename': 'ftp_v1.10.elf', 'version': 'v1.10', 'url': 'https://lista.example/ftp.elf', 'checksum': sha(self.elf)}]}).encode()
        if url.endswith('.atom'):
            return ''.join(f'<entry><link href="https://github.com/alguien/juego/releases/tag/{tag}"/><content type="html">&lt;h2&gt;Cambios&lt;/h2&gt;&lt;ul&gt;&lt;li&gt;Arreglo de {tag}&lt;/li&gt;&lt;/ul&gt;</content></entry>' for tag in self.feed).encode()
        return json.dumps({'assets': [{'name': name, 'digest': 'sha256:' + (self.digest or sha(self.zip))} for name in ('juego-windows.zip', 'juego-source.zip', 'PPSA90001.zip')]}).encode()

    def download(self, url, target, limit, progress, _cancel):
        self.asked.append(url)
        data = self.elf if url.endswith('.elf') else self.zip
        progress(len(data), len(data))
        Path(target).write_bytes(data)

    def check(self):
        found = ps5_updates.check(self.console.target)
        return found, next(app for app in found['apps'] if app.id == 'PPSA90001'), {item.file.split('_')[0].split('.')[0]: item for item in found['payloads']}

    def update(self, app):
        ps5_updates.update_app(self.console.target, app, self.work)

    def app_files(self):
        return {name: data for name, data in self.console.files.items() if name.startswith(HOME + 'PPSA90001/')}

    def leftovers(self):
        return [name for name in self.console.files if re.match('/data/deckstop/(nuevo|cambio)', name)]

    def test_versions(self):
        for old, new, exact, expected in (('v1.2.0', '1.2', True, 'current'), ('ps5-v0.1.2', 'ps5-v0.1.4', True, 'update'), ('v2.0.1-port.18', 'v2.0.1-port.20', True, 'update'),
                                          ('vk-285-355', 'vk-286-1', True, 'update'), ('V.1.1.1', 'v1.0.0', True, 'current'), ('01.000.004', 'nightly-95d376e', True, 'unknown'),
                                          ('01.000.000', 'v2.0', False, 'unknown'), ('', 'v1', True, 'unknown')):
            self.assertEqual(ps5_updates.compare(old, new, exact), expected, (old, new))
        self.assertEqual(ps5_updates.newest('1.0.4', True, ['nightly-1', '1.0.4']), ('1.0.4', 'current'))
        self.assertEqual(ps5_updates.newest('1.0.4', True, []), ('', 'none'))

    def reviewed(self, **change):
        self.listed = {'id': 'PPSA90001', 'titleid': 'PPSA90001', 'status': 'available', 'format': 'zip', 'name': 'El Juego', 'release_notes': 'Revisada', 'tag': 'v1.0-port.10', 'content_version': '01.000.001', 'sha256': sha(self.zip),
                       'source_repo': 'https://github.com/alguien/juego', 'artifact_url': 'https://github.com/alguien/juego/releases/download/v1.0-port.10/a.zip', **change}

    def test_the_catalogue_names_the_project_of_an_app_that_does_not(self):
        del self.console.files[HOME + 'PPSA90001/recompstore-install.json']
        self.assertEqual(self.check()[1].state, 'none')
        self.reviewed(name='Otra cosa')  # the same identifier in another project
        self.assertEqual((self.check()[1].state, self.check()[1].repo), ('none', ''))
        self.reviewed()
        app = self.check()[1]
        self.assertEqual((app.repo, app.latest, app.state), ('alguien/juego', 'v1.0-port.10', 'update'))
        self.update(app)
        self.assertEqual(self.console.files[HOME + 'PPSA90001/eboot.bin'], b'nuevo')
        app = self.check()[1]
        self.assertEqual((app.repo, app.version, app.state), ('alguien/juego', 'v1.0-port.10', 'current'))

    def test_the_reviewed_version_goes_before_a_test_build(self):
        self.feed = ['v1.0-port.11', 'v1.0-port.10']
        self.reviewed()
        app = self.check()[1]
        self.assertEqual((app.latest, app.state, app.package['digest'], app.notes), ('v1.0-port.10', 'update', sha(self.zip), 'Revisada'))
        self.assertFalse([url for url in self.asked if url.endswith('.atom')])
        self.reviewed(tag='nightly-1')  # it cannot be compared: the project is asked
        app = self.check()[1]
        self.assertEqual((app.latest, app.state, app.package), ('v1.0-port.11', 'update', None))
        for change in ({'source_repo': 'https://github.com/espejo/juego', 'artifact_url': 'https://github.com/espejo/juego/releases/download/v9/a.zip', 'tag': 'v9'},
                       {'artifact_url': 'https://github.com/otro/juego/releases/download/v9/a.zip', 'tag': 'v9'}, {'sha256': None, 'tag': 'v9'}):
            self.reviewed(**change)
            app = self.check()[1]
            self.assertEqual((app.repo, app.latest, app.package), ('alguien/juego', 'v1.0-port.11', None))
        self.reviewed(sha256='0' * 64)
        app, before = self.check()[1], self.app_files()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.update(app)
        self.assertEqual(self.app_files(), before)

    def test_the_package_of_the_console_is_chosen(self):
        app = ps5_updates.App('PPSA99193', '', 'PPSA99193', '', True, '', '')
        choose = lambda *names: [item['name'] for item in ps5_updates.packages(app, [{'name': name} for name in names])]
        self.assertEqual(choose('a-builder-windows-x86_64.zip', 'a-placeholder-PPSA99193.zip', 'A-PS5.zip', 'SHA256SUMS'), ['A-PS5.zip'])
        self.assertEqual(choose('daytona-installer-1.2.0.zip', 'x.zip.sha256'), ['daytona-installer-1.2.0.zip'])
        self.assertEqual(choose('Cleanup-1.9.zip', 'Cleanup_App_1.9.zip', 'Install-Setup.zip'), ['Cleanup_App_1.9.zip', 'Cleanup-1.9.zip'])

    def test_what_is_new_and_what_is_never_touched(self):
        found, app, elves = self.check()
        self.assertEqual((app.name, app.version, app.latest, app.state), ('Juego', 'v1.0-port.9', 'v1.0-port.10', 'update'))
        self.assertEqual(app.notes, 'Cambios\n\n• Arreglo de v1.0-port.10')
        self.assertEqual([other.state for other in found['apps'] if other is not app], ['none'])
        self.assertEqual((elves['ftp'].origin, elves['ftp'].latest, elves['ftp'].state), ('list', 'v1.10', 'update'))
        self.assertEqual((elves['kstuff'].origin, elves['kstuff'].state), ('manual', 'none'))
        with self.assertRaises(ValueError):
            ps5_updates.update_payload(self.console.target, elves['kstuff'], self.work)
        self.assertEqual((elves['extra'].origin, elves['extra'].state), ('', 'none'))

    def test_an_update_keeps_progress_and_can_go_back(self):
        before = self.app_files()
        _, app, _ = self.check()
        self.update(app)
        base, now = HOME + 'PPSA90001/', self.app_files()
        self.assertEqual([now[base + name] for name in ('eboot.bin', 'data/a.bin', 'data/b.bin', 'saves/uno.sav', 'config.ini')], [b'nuevo', b'a2', b'b', b'partida', b'mio'])
        self.assertEqual(self.leftovers(), [])
        self.assertFalse(list(self.work.iterdir()))
        found, app, elves = self.check()
        self.assertEqual((app.version, app.state, found['previous']), ('v1.0-port.10', 'current', [('PPSA90001', 'Juego')]))
        self.assertEqual((elves['extra'].origin, elves['extra'].state), ('app', 'update'))  # its app brings a newer one now
        ps5_updates.update_payload(self.console.target, elves['extra'], self.work)
        self.assertEqual(self.console.files[PAYLOADS + 'local/extra/extra.elf'], ELF + b'2')
        ps5_updates.restore(self.console.target, '', app)
        self.assertEqual(self.app_files(), before)
        self.assertEqual(self.leftovers(), [])

    def test_what_is_already_the_same_does_not_travel(self):
        base, new = HOME + 'PPSA90001/', '/data/deckstop/nuevo/PPSA90001/'
        many = {f'data/{i}.bin': bytes([i]) * 50 for i in range(40)}
        self.console.files.update({base + name: data for name, data in many.items()})
        self.zip = package({**many, 'data/a.bin': b'a2', 'data/7.bin': b'otro', 'config.ini': b'de fabrica', 'data/b.bin': b'b'})
        before, app = self.app_files(), self.check()[1]
        self.console.commands.clear()
        said = []
        ps5_updates.update_app(self.console.target, app, self.work, said.append)
        sent = sorted(line.removeprefix('STOR ' + new) for line in self.console.commands if line.startswith('STOR ' + new))
        self.assertEqual(sent, ['data/7.bin', 'data/a.bin', 'data/b.bin', 'deckstop-install.json', 'eboot.bin'])
        self.assertEqual({text.split(' ')[0] for text in said}, {'Descargando', 'Comparando', 'Copiando', 'Aplicando'})
        now = self.app_files()
        self.assertEqual([now[base + name] for name in ('data/7.bin', 'data/8.bin', 'config.ini')], [b'otro', many['data/8.bin'], b'mio'])
        ps5_updates.restore(self.console.target, '', app)
        self.assertEqual((self.app_files(), self.leftovers()), (before, []))

    def test_a_console_with_few_connections_is_updated_too(self):
        app, connections = self.check()[1], []

        def refuse(line):
            if line.startswith('USER'):
                connections.append(line)
                return '421 no más' if len(connections) in (2, 3) else None
        self.console.refuse = refuse
        self.update(app)
        self.assertEqual((self.app_files()[HOME + 'PPSA90001/eboot.bin'], self.leftovers()), (b'nuevo', []))

    def test_a_cut_swap_leaves_the_app_as_it_was(self):
        before = self.app_files()
        _, app, _ = self.check()
        self.console.refuse = lambda line: '451 no se pudo' if line == f'RNTO {HOME}PPSA90001/data/b.bin' else None
        with self.assertRaisesRegex(ValueError, 'quedó como estaba'):
            self.update(app)
        self.assertEqual((self.app_files(), self.leftovers()), (before, []))

    def test_an_interrupted_swap_is_repaired_first(self):
        _, app, _ = self.check()
        self.console.files['/data/deckstop/cambio/PPSA90001/eboot.bin'] = self.console.files.pop(HOME + 'PPSA90001/eboot.bin')
        self.update(app)
        self.assertEqual(self.console.files['/data/deckstop/anterior/PPSA90001/eboot.bin'], b'viejo')

    def test_nothing_changes_with_a_bad_package(self):
        before = self.app_files()
        good = self.zip
        for data, digest, message in ((good, '0' * 64, 'SHA-256'), (package({}, title='PPSA90009', root='PPSA90009/'), None, 'otra aplicación'), (b'nada', None, 'dañado'),
                                      (package({'../fuera': b'x'}), None, 'inseguras')):
            self.zip, self.digest = data, digest
            with self.assertRaisesRegex(ValueError, message):
                self.update(self.check()[1])
            self.assertEqual((self.app_files(), self.leftovers()), (before, []))

    def test_what_arrives_damaged_is_not_used(self):
        before, listing = self.app_files(), self.console.listing
        _, app, _ = self.check()

        def damage(line):
            if line == 'RETR /data/deckstop/nuevo/PPSA90001/eboot.bin':
                self.console.files['/data/deckstop/nuevo/PPSA90001/eboot.bin'] = b'nuevX'
        self.console.refuse = damage
        with self.assertRaisesRegex(ValueError, 'llegó dañado'):
            self.update(app)
        self.assertEqual((self.app_files(), self.leftovers(), self.console.listing), (before, [], listing))

    def test_executables_are_read_as_they_were_sent(self):
        self.zip = package({'libc.prx': b'SELF123'})
        for starts in (True, False):
            self.console.decrypts = starts
            app = self.check()[1]
            app.latest = 'v1.0-port.10'
            self.update(app)
            self.assertEqual(self.console.files[HOME + 'PPSA90001/libc.prx'], b'SELF123')

    def test_an_open_app_is_not_changed_and_cancelling_is_clean(self):
        before = self.app_files()
        _, app, _ = self.check()
        log = '/data/shadowmount/debug.log'
        self.console.files[log] = b'[1] ShadowMount+ v1\n[GAME] started: PPSA90001\n'
        with self.assertRaisesRegex(ValueError, 'Cerrar Juego'):
            self.update(app)
        self.console.files[log] += b'game stopped: pid=3 title=PPSA90001\n'
        cancel = threading.Event()

        def progress(text):
            if text.startswith('Copiando'):
                cancel.set()
        with self.assertRaises(ports.Cancelled):
            ps5_updates.update_app(self.console.target, app, self.work, progress, cancel)
        self.assertEqual((self.app_files(), self.leftovers()), (before, []))

    def test_a_payload_keeps_its_folder_and_can_go_back(self):
        folder = PAYLOADS + 'repo/ftp@1/'
        before = {name: data for name, data in self.console.files.items() if name.startswith(folder)}
        _, _, elves = self.check()
        good, self.elf = self.elf, b'otra cosa'
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            ps5_updates.update_payload(self.console.target, elves['ftp'], self.work)
        self.elf = good
        ps5_updates.update_payload(self.console.target, elves['ftp'], self.work)
        self.assertEqual({name for name in self.console.files if name.startswith(folder)}, {folder + 'ftp_v1.10.elf', folder + 'meta.json'})
        meta = json.loads(self.console.files[folder + 'meta.json'])
        self.assertEqual([meta[key] for key in ('id', 'filename', 'version', 'checksum', 'source_url')], ['ftp', 'ftp_v1.10.elf', 'v1.10', sha(good), LIST])
        found, _, elves = self.check()
        self.assertEqual((elves['ftp'].state, found['previous']), ('current', [('elf/repo-ftp@1', 'ftp')]))
        ps5_updates.restore(self.console.target, 'repo-ftp@1', None, elves['ftp'].folder)
        self.assertEqual({name: data for name, data in self.console.files.items() if name.startswith(folder)}, before)

    def test_the_page(self):
        state = BridgeState(Store(self.work / 'state'), ROOT)
        state.ps5_found = {'target': self.console.target, 'address': '10.0.0.2', 'emulators': [], 'ports': [], 'needs': [], 'suggested': []}

        def job(name):
            started = ui_tools.run(state, 'ps5-updates', '', name, {}, background=True)['job']
            for _ in range(500):
                if started['status'] != 'running':
                    return started['status'], started['message']
                threading.Event().wait(.02)
            self.fail('no terminó')
        page = lambda: ui_tools.form(state, 'ps5-updates')
        self.assertEqual([item['id'] for item in page()['actions']], ['check'])
        self.assertEqual(job('all')[0], 'error')
        self.assertEqual(job('check')[0], 'done')
        form = page()
        json.dumps(_localized_form(form))
        self.assertEqual([item['title'] for item in form['fields'][1]['rows']], ['Juego', 'ftp'])
        result = ui_tools.run(state, 'ps5-updates', '', form['fields'][1]['rows'][0]['actions'][1]['id'], {})
        self.assertEqual(result['notes'], {'title': 'Juego v1.0-port.10', 'text': 'Cambios\n\n• Arreglo de v1.0-port.10'})
        self.assertTrue(any('a mano' in item.get('text', '') for item in form['fields']))
        self.assertEqual([item['actions'] for field in form['fields'] for item in field.get('rows', []) if item['detail'] == 'kstuff.elf'], [[]])
        status, message = job('all')
        self.assertEqual((status, message.split('\n')[0]), ('done', 'Actualizados: 2 de 2'))
        self.assertEqual(self.console.files[HOME + 'PPSA90001/eboot.bin'], b'nuevo')
        self.assertEqual(job('back:PPSA90001')[0], 'done')
        self.assertEqual(self.console.files[HOME + 'PPSA90001/eboot.bin'], b'viejo')


class Page(BaseHTTPRequestHandler):
    kind, body = 'text/html', b'<html><title>Payload Manager v0.6.6 by X (f4f0, built)</title>'

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', self.kind)
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *_):
        pass


class Service(Page):
    kind, body = 'application/json', b'{}'


class Ps5CatalogTests(unittest.TestCase):
    PNG = b'\x89PNG de prueba'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        param = json.dumps({'titleId': 'PPSA90002', 'localizedParameters': {'defaultLanguage': 'es', 'es': {'titleName': 'Otro'}}}).encode()
        self.console = FakeConsole({HOME + 'PPSA90002/eboot.bin': b'x', HOME + 'PPSA90002/sce_sys/param.json': param, HOME + 'PPSA90002/sce_sys/icon0.png': self.PNG,
                                    PAYLOADS + 'local/ya/ya.elf': ELF, PAYLOADS + 'local/ya/meta.json': b'{"kind": "local", "filename": "ya.elf"}'})
        self.addCleanup(self.console.close)
        self.zip, self.elf = package({'data/a.bin': b'a'}), ELF + b'nuevo'
        app = {'status': 'available', 'format': 'zip', 'category': 'emulators', 'version': '1.0', 'size': 5, 'icon_small': ps5_catalog.APPS + 'icons/x.png'}
        self.index = [{**app, 'id': 'PPSA90001', 'titleid': 'PPSA90001', 'name': 'Nuevo', 'downloads': 1}, {**app, 'id': 'PPSA90002', 'titleid': 'PPSA90002', 'name': 'Ocupado', 'downloads': 9},
                      {**app, 'id': 'PPSA90003', 'titleid': 'PPSA90003', 'name': 'Tienda', 'category': 'store'}, {**app, 'id': '../x', 'titleid': 'PPSA90004'}, {'status': 'coming_soon'}, 7]
        self.entry = {**app, 'titleid': 'PPSA90001', 'tag': 'v1.0', 'source_repo': 'https://github.com/alguien/juego', 'artifact_url': 'https://github.com/alguien/juego/releases/download/v1.0/a.zip', 'sha256': sha(self.zip)}
        elf = {'version': 'v2', 'url': 'https://lista.example/x.elf', 'checksum': sha(self.elf), 'category': 'Utilities & Tools'}
        self.elves = [{**elf, 'id': 'util', 'name': 'util', 'filename': 'util_v2.elf', 'icon_key': 'a' * 64}, {**elf, 'id': 'ya', 'name': 'ya', 'filename': 'ya_v2.elf'}, {**elf, 'id': 'kstuff', 'name': 'kstuff', 'filename': 'kstuff.elf'}]
        for target, value in (('deck_library.ports.download', self.download), ('deck_library.ps5_updates.updates.fetch', self.fetch)):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fetch(self, url, *_):
        return json.dumps({'apps': self.index} if url.endswith('index.json') else {'icons_url': 'icons.json', 'payloads': self.elves} if url == ps5_catalog.PAYLOADS
                          else {'icons': {'a' * 64: 'data:image/png;base64,iVBORw0K'}} if url.endswith('/icons.json') else self.entry).encode()

    def download(self, url, target, *_):
        Path(target).write_bytes(self.elf if url.endswith('.elf') else self.zip)

    def offers(self):
        listed = ps5_catalog.load(self.console.target, self.work)
        return listed, {offer.name: offer for offer in listed['offers']}

    def test_what_can_be_installed(self):
        listed, offers = self.offers()
        self.assertEqual({name: offer.there for name, offer in offers.items()}, {'Ocupado': 'Otro', 'Nuevo': '', 'util': '', 'ya': 'ya'})
        self.assertEqual((listed['manual'], listed['manager']), (['kstuff'], True))
        self.assertTrue(Path(offers['util'].icon).is_file())
        ps5_catalog.app_icons(self.console.target, ['PPSA90002', 'PPSA90009'], self.work)
        self.assertEqual(Path(ps5_catalog.saved_icon(self.work, 'PPSA90002')).read_bytes(), self.PNG)

    def test_both_kinds_are_installed(self):
        _, offers = self.offers()
        for name in ('Nuevo', 'util'):
            ps5_catalog.install(self.console.target, offers[name], self.work)
        files = self.console.files
        self.assertEqual(files[HOME + 'PPSA90001/data/a.bin'], b'a')
        self.assertEqual(json.loads(files[HOME + 'PPSA90001/deckstop-install.json'])['repo'], 'alguien/juego')
        self.assertEqual(files[PAYLOADS + 'repo/util@e8cce5d1/util_v2.elf'], self.elf)
        self.assertEqual(json.loads(files[PAYLOADS + 'repo/util@e8cce5d1/meta.json'])['id'], 'util')
        self.assertFalse([name for name in files if '/nuevo/' in name])
        app = next(app for app in ps5_updates.apps(self.console.target) if app.id == 'PPSA90001')
        self.assertEqual((app.repo, app.version), ('alguien/juego', 'v1.0'))
        for name in ('Nuevo', 'util'):
            with self.assertRaises(ValueError):
                ps5_catalog.install(self.console.target, offers[name], self.work)

    def test_nothing_unverified_is_installed(self):
        _, offers = self.offers()
        before, good = dict(self.console.files), self.entry
        for change in ({'sha256': '0' * 64}, {'sha256': None}, {'artifact_url': 'https://github.com/otro/juego/releases/download/v1.0/a.zip'}, {'titleid': 'PPSA90005'}, {'source_repo': 'https://otro.example/a/b'}):
            self.entry = {**good, **change}
            with self.assertRaises(ValueError):
                ps5_catalog.install(self.console.target, offers['Nuevo'], self.work)
        self.entry, self.elf = good, ELF + b'cambiado'
        with self.assertRaises(ValueError):
            ps5_catalog.install(self.console.target, offers['util'], self.work)
        self.assertEqual(self.console.files, before)

    def test_the_page(self):
        state = BridgeState(Store(self.work / 'state'), ROOT)
        context = ui_tools.Context(state, 'ps5', '', {'address': '%s:%s' % self.console.target})
        ui_tools.available(state, 'ps5')
        tool = ui_tools.TOOLS['ps5-catalog']
        for name in ('search', 'list'):
            tool.run(context, name, lambda _text: None, None)
        rows = lambda: [row for field in tool.form(context)['fields'] for row in field.get('rows', []) if row['title'] in ('Nuevo', 'Ocupado')]
        self.assertEqual([(row['title'], len(row['actions'])) for row in rows()], [('Nuevo', 1), ('Ocupado', 0)])
        tool.run(context, rows()[0]['actions'][0]['id'], lambda _text: None, None)
        self.assertIn(HOME + 'PPSA90001/eboot.bin', self.console.files)
        self.assertEqual([row['actions'] for row in rows()], [[], []])


class Ps5SitesTests(unittest.TestCase):
    def serve(self, handler):
        server = HTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def stop():
            server.shutdown()
            server.server_close()
        return server.server_port, stop

    def test_pages_are_found_named_and_remembered(self):
        (page, close), (service, close_service) = self.serve(Page), self.serve(Service)
        self.addCleanup(close_service)
        with tempfile.TemporaryDirectory() as temp, patch('deck_library.ps5_sites.USUAL', [page, service]):
            state = BridgeState(Store(Path(temp)), ROOT)
            look = lambda: ui_tools.run(state, 'ps5-sites', '', 'look')['sites']
            form = lambda: ui_tools.form(state, 'ps5-sites')
            self.assertEqual(look(), [])  # no console yet
            ui_tools.Context(state, 'ps5').save_prefs(ps5_address='127.0.0.1')
            self.assertEqual(look(), [{'port': page, 'name': 'Payload Manager', 'url': f'http://127.0.0.1:{page}/'}])
            self.assertEqual([item['url'] for item in form()['fields'] if item['type'] == 'link'], [f'http://127.0.0.1:{page}/'])
            json.dumps(_localized_form(form()))
            close()
            with patch('deck_library.ps5_sites.USUAL', []):
                self.assertEqual(look(), [])
                saved = next(item for item in form()['fields'] if item['type'] == 'rows')['rows']
                self.assertEqual([(item['title'], item['ok']) for item in saved], [('Payload Manager', None)])
                ui_tools.run(state, 'ps5-sites', '', f'forget:{page}')
                self.assertFalse([item for item in form()['fields'] if item['type'] == 'rows'])

    def test_loaders_are_never_contacted(self):
        self.assertFalse(ps5_sites.LOADERS & {*ps5_sites.USUAL, *ps5_sites.EVERY})
        self.assertEqual(ps5_sites.saved([{'port': 9021, 'name': 'x'}, {'port': '1'}, 'x', {'port': 8084}]), [{'port': 8084, 'name': 'Sitio 8084'}])


if __name__ == '__main__':
    unittest.main()
