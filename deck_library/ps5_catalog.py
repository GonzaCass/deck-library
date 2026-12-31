"""Homebrew apps and payloads (.elf) a PS5 does not have yet, from two public lists, and the pictures of the ones it has.

Apps come from the open catalogue of ProsperoStore, which lists native homebrew only and points to the release each developer
publishes, with its SHA-256. Payloads come from the list Payload Manager uses. Nothing is hosted here, and nothing is replaced:
an app whose title is already on the console is only shown as installed.
"""
import base64
import ftplib
import json
import re
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from . import ports, ps5_updates, updates
from .ps5_ftp import HOMEBREW, Console
from .ps5_updates import MANAGER, clean

APPS = 'https://prosperostore.net/api/v1/'
PAYLOADS = 'https://itsplk.github.io/ps5-payloads-mirror/payloads_v2.json'
SOURCE = 'e8cce5d1'  # how Payload Manager calls that list: the start of the SHA-256 of its address
KINDS = {'console-ports': 'consoles', 'pc-ports': 'pc', 'emulators': 'emulators', 'homebrew-games': 'games', 'video': 'media', 'music': 'media', 'streaming': 'media'}
HIDDEN = {'store'}  # other stores bring their own lists, which nobody checks here
TITLE = re.compile(r'[A-Z]{4}\d{5}')
PICTURE = re.compile(r'data:image/(png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)')
MAX_LIST, MAX_ICON = 16 * 1024 ** 2, 8 * 1024 ** 2


class Offer:
    """Something that can be installed. there: how the console calls what already has its place, or ''."""

    def __init__(self, kind, ident, title, name, author, note, version, size, icon, source=None):
        self.kind, self.id, self.title, self.name, self.author, self.note = kind, ident, title, name, author, note
        self.version, self.size, self.icon, self.source, self.there = version, size, icon, source, ''


def _json(url, fetch):
    found = json.loads((fetch or updates.fetch)(url, MAX_LIST))
    if not isinstance(found, dict):
        raise ValueError('El catálogo respondió algo inesperado.')
    return found


def _entries(value):
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


# --- pictures ------------------------------------------------------------------------------------------

def saved_icon(folder, ident):
    """The picture of an installed app that was read before, or ''."""
    return next((str(path) for path in sorted(Path(folder).glob(f'{ident}-*.png'), reverse=True)), '') if TITLE.match(ident) else ''


def app_icons(target, idents, folder):
    """{app: picture} of installed apps. Each one is read once and again only when its size changes."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def some(part):
        found = {}
        try:
            with Console(target) as console:
                for ident in part:
                    base = f'{HOMEBREW}/{ident}/sce_sys'
                    size = next((entry.size for entry in console.list(base) if entry.name == 'icon0.png'), 0)
                    path = folder / f'{ident}-{size}.png'
                    if size and size <= MAX_ICON and not path.is_file():
                        data = console.read(base + '/icon0.png', MAX_ICON)
                        if data[:4] != b'\x89PNG':
                            continue
                        for old in folder.glob(f'{ident}-*.png'):
                            old.unlink(missing_ok=True)
                        draft = path.with_suffix('.part')
                        draft.write_bytes(data)
                        draft.replace(path)
                    if path.is_file():
                        found[ident] = str(path)
        except (OSError, EOFError, ValueError, ftplib.Error):
            pass  # a picture is never a reason to fail
        return found
    idents = [ident for ident in dict.fromkeys(idents) if ps5_updates.FOLDER.fullmatch(ident)]
    with ThreadPoolExecutor(3) as pool:
        return {ident: path for part in pool.map(some, [idents[i::3] for i in range(3)]) for ident, path in part.items()}


def payload_icons(folder, fetch=None):
    """({payload id: picture}, the public list)."""
    published = _json(PAYLOADS, fetch)
    entries, found, folder = _entries(published.get('payloads')), {}, Path(folder)
    try:
        pictures = _json(urljoin(PAYLOADS, str(published.get('icons_url') or 'icons.json')), fetch).get('icons')
        folder.mkdir(parents=True, exist_ok=True)
        for entry in entries:
            key = str(entry.get('icon_key') or '')
            picture = PICTURE.fullmatch(str(pictures.get(key) or '')) if re.fullmatch(r'[0-9a-f]{64}', key) else None
            if picture:
                path = folder / f'elf-{key[:20]}.{picture[1]}'
                if not path.is_file():
                    path.write_bytes(base64.b64decode(picture[2]))
                found[str(entry.get('id'))] = str(path)
    except (OSError, ValueError, AttributeError):
        pass
    return found, entries


def _plain(name):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'(?:[-_ ]v?\d[\w.]*)?\.elf$', '', name.lower()))


def icon_of(item, pictures):
    """The picture of an installed payload: by its id, or by its name when it was added by hand."""
    return pictures.get(str(item.meta.get('id'))) or next((path for ident, path in pictures.items() if _plain(ident) == _plain(item.file)), '')


# --- the list ------------------------------------------------------------------------------------------

def load(target, folder, progress=lambda text: None, cancel=None, fetch=None):
    """{'offers', 'manual', 'manager'}: what can be installed, the payloads that depend on the firmware, and whether the console has a payload manager."""
    progress('Buscando los homebrews de la PS5')
    installed = {}
    for app in ps5_updates.apps(target):
        installed.setdefault(app.title, app.name)
        installed.setdefault(app.id[:9], app.name)
    ports.check_cancel(cancel)
    progress('Buscando qué hay para instalar')
    offers = []
    for entry in sorted(_entries(_json(APPS + 'index.json', fetch).get('apps')), key=lambda entry: -(entry['downloads'] if isinstance(entry.get('downloads'), int) else 0)):
        ident, title, category = str(entry.get('id') or entry.get('titleid')), str(entry.get('titleid')), entry.get('category')
        if entry.get('status') != 'available' or entry.get('format') != 'zip' or category in HIDDEN or not TITLE.fullmatch(title) or not re.fullmatch(re.escape(title) + r'(?:-[\w.-]+)?', ident):
            continue
        icon = str(entry.get('icon_small') or '')
        offer = Offer(KINDS.get(category, 'tools'), ident, title, clean(entry.get('name')) or title, clean(entry.get('author')), clean(entry.get('description'), 400),
                      clean(entry.get('version'), 60), entry['size'] if isinstance(entry.get('size'), int) else 0, icon if icon.startswith(APPS) else '')
        offer.there = installed.get(title, '')
        offers.append(offer)
    ports.check_cancel(cancel)
    pictures, published = payload_icons(folder, fetch)
    with Console(target) as console:
        manager = ps5_updates._exists(console, MANAGER)
        have = ps5_updates.payloads(console) if manager else []
    manual = []
    for entry in published:
        ident, file, name = str(entry.get('id')), str(entry.get('filename')), clean(entry.get('name'))
        if not re.fullmatch(r'[\w.-]{1,60}', ident) or not name:
            continue
        if ps5_updates.DELICATE.search(' '.join((file, name, ident, clean(entry.get('category'))))):
            manual.append(name)
        elif re.fullmatch(r'[\w.() -]+\.elf', file, re.I) and re.fullmatch(r'[0-9a-f]{64}', str(entry.get('checksum'))) and str(entry.get('url')).startswith('https://'):
            offer = Offer('elf', ident, '', name, '', clean(entry.get('description'), 400), clean(entry.get('version'), 60), 0, pictures.get(ident, ''), entry)
            offer.there = next((item.name for item in have if item.meta.get('id') == ident or _plain(item.file) == _plain(ident)), '')
            offers.append(offer)
    return {'offers': offers, 'manual': manual, 'manager': manager}


# --- installing ----------------------------------------------------------------------------------------

def install(target, offer, work, progress=lambda text: None, cancel=None, fetch=None):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ps5-', dir=work) as folder:
        (_install_payload if offer.kind == 'elf' else _install_app)(target, offer, folder, progress, cancel, fetch)


def _install_app(target, offer, folder, progress, cancel, fetch):
    entry = _json(f'{APPS}apps/{offer.id}.json', fetch)
    source, url, digest = str(entry.get('source_repo')), str(entry.get('artifact_url')), str(entry.get('sha256')).lower()
    repo = source.removeprefix('https://github.com/')
    # The file has to be in a release of the project the catalogue names, and be the one that was reviewed.
    if entry.get('status') != 'available' or entry.get('format') != 'zip' or entry.get('titleid') != offer.title or not ps5_updates.REPO.fullmatch(repo) \
            or not url.lower().startswith(f'https://github.com/{repo}/releases/download/'.lower()) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('El catálogo no trae una descarga que se pueda comprobar.')
    path = ps5_updates._download({'name': offer.name, 'url': url, 'digest': digest}, folder, ports.MAX_DOWNLOAD, progress, cancel)
    app = ps5_updates.App(offer.title, offer.name, offer.title, '', False, '', repo)
    try:
        ps5_updates.install(target, app, path, clean(entry.get('tag'), 60) or offer.version, progress, cancel, new=True)
    except zipfile.BadZipFile:
        raise ValueError('El paquete está dañado.') from None


def _install_payload(target, offer, folder, progress, cancel, _fetch):
    entry, file = offer.source, offer.source['filename']
    data = ps5_updates._download({'name': offer.name, 'url': entry['url'], 'digest': entry['checksum']}, folder, ps5_updates.MAX_ELF, progress, cancel).read_bytes()
    if data[:4] != b'\x7fELF':
        raise ValueError('El archivo descargado no es un .elf.')
    meta = {'schema': 2, 'kind': 'repo', 'filename': file, 'installed_at': datetime.now().astimezone().strftime('%Y-%m-%dT%H:%M:%S%z'), 'id': offer.id, 'source_url': PAYLOADS, 'source_name': 'Official Repository',
            **{key: str(entry.get(key) or '') for key in ('name', 'version', 'checksum', 'last_update', 'url', 'source', 'source_direct', 'category', 'description', 'author', 'details_url')}}
    base, staged = f'{MANAGER}/repo/{offer.id}@{SOURCE}', f'{ps5_updates.WORK}/nuevo/elf-{offer.id}'
    try:
        with Console(target, 60) as console:
            if ps5_updates._exists(console, base):
                raise ValueError('La lista cambió. Buscar otra vez.')
            ps5_updates._remove_tree(console, staged)
            folders = ps5_updates.Folders(console)
            folders.make(staged)
            progress(f'Copiando {offer.name}')
            ps5_updates._write(console, f'{staged}/{file}', data)
            ps5_updates._write(console, f'{staged}/meta.json', json.dumps(meta, indent=2, ensure_ascii=False).encode())
            if ps5_updates._digest(console, f'{staged}/{file}') != entry['checksum']:
                raise ValueError('Un archivo llegó dañado a la PS5. No se cambió nada: probar otra vez.')
            ports.check_cancel(cancel)
            folders.make(MANAGER + '/repo')
            console.rename(staged, base)
    finally:
        ps5_updates._tidy(target, staged)
