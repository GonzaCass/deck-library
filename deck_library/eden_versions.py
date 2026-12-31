"""Choose which Eden runs the Switch games. Every version is kept in the app's own folder, and the chosen one is copied over the
Eden.AppImage that Steam, EmuDeck and the library already open, so no shortcut changes.

The kept copies live outside ~/Applications on purpose: EmuDeck opens the first eden*.AppImage it finds there."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import threading
import time

from . import ports, updates
from .content import eden_paths, emulator_busy, switch_id
from .models import atomic_json

STABLE = 'https://git.eden-emu.dev/api/v1/repos/eden-emu/eden/releases?limit=5'
NIGHTLY = 'https://git.eden-emu.dev/api/v1/repos/eden-ci/nightly/releases?limit=3'
LINK = r'https://(?:stable|nightly)\.eden-emu\.dev/[\w.-]+/Eden-Linux-[\w.-]*{build}-clang-pgo\.AppImage'
LIMIT = 400 * 1024 * 1024
BACKUPS = 3
SAVES_LIMIT = 2 * 1024 ** 3
# Games with a known error in some versions, told where the version is chosen.
KNOWN = {'0100965017338000': (('v0.2.0', 'v0.2.1'), 'Eden 0.2.0 y 0.2.1 pueden cerrarse con este juego en placas AMD, como la de la Deck. La versión de prueba incluye un arreglo.')}
_lock = threading.Lock()
_found: dict = {'at': 0.0, 'rows': []}


def folder(store) -> pathlib.Path:
    return store.root / 'eden-versions'


def _index(store) -> dict:
    try:
        value = json.loads((folder(store) / 'index.json').read_text())
    except (OSError, ValueError):
        return {}
    rows = value.get('versions') if isinstance(value, dict) else None
    return {k: v for k, v in rows.items() if isinstance(v, dict) and (folder(store) / str(v.get('file') or '-')).is_file()} if isinstance(rows, dict) else {}


def _save(store, rows) -> None:
    atomic_json(folder(store) / 'index.json', {'versions': rows})


def _is_eden(path) -> bool:
    name = pathlib.Path(path).name.lower()
    return name.startswith('eden') and name.endswith('.appimage')


def active(entries, home=None) -> pathlib.Path | None:
    """The Eden.AppImage that opens the Switch games, or nothing when Eden is a Flatpak or is not installed."""
    for entry in entries:
        if entry.platform == 'Switch' and entry.command and _is_eden(entry.command[0]) and pathlib.Path(entry.command[0]).is_file():
            return pathlib.Path(entry.command[0]).resolve()
    base = pathlib.Path(home or pathlib.Path.home()) / 'Applications'
    return next((p.resolve() for p in sorted(base.glob('*')) if _is_eden(p) and p.is_file()), None)


def sha1(path) -> str:
    digest = hashlib.sha1()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _logged_version(path, config=None) -> str:
    """The version Eden wrote in its own log, when that log is newer than the program."""
    log = eden_paths(config_dir=config)['data'] / 'log/eden_log.txt'
    try:
        if log.stat().st_mtime < path.stat().st_mtime:
            return ''
        with log.open(errors='replace') as stream:
            found = re.search(r'Eden Version:.*?\b(v\d+\.\d+\.\d+(?:-rc\d+)?)', stream.read(20000))
    except OSError:
        return ''
    return found.group(1) if found else ''


def current(store, path, config=None) -> dict:
    """The version in use: one of the kept ones, or the one that was there before."""
    digest = sha1(path)
    for ident, row in _index(store).items():
        if row.get('sha1') == digest:
            return {**row, 'id': ident}
    version = _logged_version(path, config)
    return {'id': version or 'previa-' + digest[:8], 'name': version, 'kind': 'stable' if version else 'other', 'date': '', 'sha1': digest}


def build() -> str:
    """Eden publishes one build for the Steam Deck and one for other computers."""
    try:
        product = pathlib.Path('/sys/devices/virtual/dmi/id/product_name').read_text().strip()
    except OSError:
        product = ''
    return 'steamdeck' if product in ('Jupiter', 'Galileo') else 'amd64'


def parse(releases, kind, target) -> list[dict]:
    found = []
    for release in releases if isinstance(releases, list) else []:
        body, tag = str(release.get('body') or ''), str(release.get('tag_name') or '')
        pattern = LINK.replace('{build}', target)
        program = re.search(pattern + r'(?=[)\s])', body)
        check = re.search(pattern + r'\.zsync(?=[)\s])', body)
        if not program or not check or not re.fullmatch(r'[\w.-]{1,60}', tag):
            continue
        found.append({'id': tag if kind == 'stable' else 'nightly-' + tag.rsplit('.', 1)[-1], 'name': tag if kind == 'stable' else tag.rsplit('.', 1)[-1],
                      'kind': kind, 'date': str(release.get('published_at') or '')[:10], 'url': program.group(0), 'check': check.group(0)})
    return found


def releases(fetch=updates.fetch_json) -> list[dict]:
    """The versions Eden offers for this computer: the newest test build first, then the stable ones."""
    with _lock:
        if _found['rows'] and time.time() - _found['at'] < 600:
            return list(_found['rows'])
    target = build()
    rows = parse(fetch(NIGHTLY), 'nightly', target)[:1] + parse(fetch(STABLE), 'stable', target)
    with _lock:
        _found.update(at=time.time(), rows=rows)
    return list(rows)


def expected(row, fetch=updates.fetch) -> tuple[str, int]:
    """The SHA-1 and size that Eden publishes for the file."""
    head = fetch(row['check'], 8 * 1024 * 1024, 30).split(b'\n\n', 1)[0].decode('ascii', 'replace')
    digest, size = re.search(r'^SHA-1: ([0-9a-f]{40})$', head, re.M), re.search(r'^Length: (\d+)$', head, re.M)
    if not digest or not size:
        raise ValueError('Eden no publicó la comprobación de esta versión. No se instaló.')
    return digest.group(1), int(size.group(1))


def _keep(store, ident, source, details, move=False) -> dict:
    """Add one program to the kept versions."""
    rows, target = _index(store), folder(store) / (re.sub(r'[^\w.-]', '_', ident) + '.AppImage')
    target.parent.mkdir(parents=True, exist_ok=True)
    if move:
        os.replace(source, target)
    else:
        partial = target.with_suffix('.part')
        shutil.copyfile(source, partial)
        os.replace(partial, target)
    target.chmod(0o755)
    rows[ident] = {k: details.get(k, '') for k in ('name', 'kind', 'date', 'sha1')} | {'file': target.name}
    _save(store, rows)
    return {**rows[ident], 'id': ident}


def backup(store, config=None) -> pathlib.Path:
    """Copy Eden's settings and saves before another version opens them. The last three copies are kept."""
    paths, base = eden_paths(config_dir=config), store.root / 'eden-backups'
    target = base / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    sources = [(paths['config'], 'config'), (paths['nand'] / 'user/save', 'nand/user/save'), (paths['nand'] / 'system/save', 'nand/system/save')]
    sources = [(path.resolve(), name) for path, name in sources if path.is_dir()]
    size = sum(f.stat().st_size for path, _ in sources for f in path.rglob('*') if f.is_file())
    if size > SAVES_LIMIT:
        raise ValueError('Las partidas de Eden ocupan más de 2 GB. Hacer una copia a mano antes de cambiar de versión.')
    if size + 64 * 1024 ** 2 > shutil.disk_usage(store.root).free:
        raise ValueError('No hay espacio para respaldar las partidas de Eden.')
    for path, name in sources:
        shutil.copytree(path, target / name, symlinks=True)
    target.mkdir(parents=True, exist_ok=True)
    for old in sorted(p for p in base.iterdir() if p.is_dir() and re.fullmatch(r'\d{8}-\d{6}-\d{6}', p.name))[:-BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)
    return target


def use(store, ident, entries, config=None, progress=lambda text: None, cancel=None, transfer=None, fetch=updates.fetch, find=releases) -> dict:
    """Make one version the one that opens the games, downloading it when it is not kept yet."""
    path = active(entries)
    if path is None:
        raise ValueError('No se encuentra Eden.AppImage en esta Deck.')
    if emulator_busy():
        raise ValueError('Cerrar Eden antes de cambiar de versión.')
    running = current(store, path, config)
    if running['id'] == ident:
        return running
    chosen = _index(store).get(ident)
    chosen = {**chosen, 'id': ident} if chosen else None
    if chosen is None:
        row = next((r for r in find() if r['id'] == ident), None)
        if row is None:
            raise ValueError('Esta versión ya no está publicada.')
        progress('Consultando la versión…')
        digest, size = expected(row, fetch)
        if size > LIMIT:
            raise ValueError('El archivo supera el límite de tamaño.')
        same = next(({**v, 'id': k} for k, v in _index(store).items() if v.get('sha1') == digest), None)
        if running['sha1'] == digest:
            _keep(store, ident, path, row | {'sha1': digest})
            return current(store, path, config)
        chosen = same or _download(store, row, digest, size, path.stat().st_size, cancel, transfer)
    if sha1(folder(store) / chosen['file']) != chosen['sha1']:
        raise ValueError('La copia guardada de esta versión está dañada. Borrarla y descargarla otra vez.')
    ports.check_cancel(cancel)
    progress('Respaldando los ajustes y las partidas…')
    backup(store, config)
    if running['id'] not in _index(store) or _index(store)[running['id']].get('sha1') != running['sha1']:
        # Never replace another kept version that has the same name.
        name = running['id'] if running['id'] not in _index(store) else running['id'] + '-' + running['sha1'][:8]
        _keep(store, name, path, running)
    progress('Cambiando la versión…')
    if emulator_busy():
        raise ValueError('Cerrar Eden antes de cambiar de versión.')
    temporary = path.with_name('.deck-library-eden.tmp')
    try:
        shutil.copyfile(folder(store) / chosen['file'], temporary)
        temporary.chmod(0o755)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return chosen


def _download(store, row, digest, size, replaced, cancel, transfer) -> dict:
    base = folder(store)
    base.mkdir(parents=True, exist_ok=True)
    # The download, the copy put in place and the copy of the version in use.
    if size * 2 + replaced + 64 * 1024 ** 2 > shutil.disk_usage(base).free:
        raise ValueError('No hay espacio para otra versión de Eden. Liberar unos 300 MB y volver a intentar.')
    partial = base / 'download.part'
    try:
        ports.download(row['url'], partial, LIMIT, transfer, cancel)
        with partial.open('rb') as stream:
            program = stream.read(4) == b'\x7fELF'
        if partial.stat().st_size != size or not program or sha1(partial) != digest:
            raise ValueError('La descarga no coincide con la que publicó Eden. No se instaló.')
        return _keep(store, row['id'], partial, row | {'sha1': digest}, move=True)
    finally:
        partial.unlink(missing_ok=True)


def remove(store, ident, entries, config=None) -> None:
    rows, path = _index(store), active(entries)
    if ident not in rows:
        raise ValueError('Esta versión no está guardada.')
    if path is not None and current(store, path, config)['id'] == ident:
        raise ValueError('Es la versión en uso. Elegir otra antes de borrarla.')
    (folder(store) / rows.pop(ident)['file']).unlink(missing_ok=True)
    _save(store, rows)


def overview(store, entries, config=None, find=releases) -> dict:
    """What the page shows: every version once, the one in use first."""
    path = active(entries)
    if path is None:
        raise ValueError('No se encuentra Eden.AppImage en esta Deck.')
    running, kept, offline = current(store, path, config), _index(store), False
    try:
        offered = find()
    except (OSError, ValueError):
        offered, offline = [], True
    rows = {running['id']: {**running, 'date': running['date'] or next((r['date'] for r in offered if r['id'] == running['id']), '')}}
    for row in offered + [{**v, 'id': k} for k, v in kept.items()]:
        rows.setdefault(row['id'], row)
    return {'offline': offline, 'versions': [{**row, 'active': key == running['id'], 'kept': key in kept} for key, row in rows.items()]}


def advice(entry, version) -> str:
    """The known error of this game in the version in use."""
    known = KNOWN.get(switch_id(entry)) if entry else None
    return known[1] if known and version in known[0] else ''
