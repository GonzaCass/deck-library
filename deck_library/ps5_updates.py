"""New versions of the homebrew apps and payloads (.elf) a PS5 already has.

A package is downloaded from the project that publishes it and checked. Creating a file is slow on the console (about 20 ms
each) and reading one is not, so an update first finds out which files are already the same and copies only the others, to a
separate folder, where they are read back. Only then are files swapped, by renaming, and the replaced ones are kept to go back. Saved games, settings and files the
package does not have are left alone. The folders and the note about each version are the same ones Deckstop uses.
"""
import ftplib
import hashlib
import html
import io
import json
import re
import tempfile
import threading
import urllib.error
import urllib.parse
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import ports, updates
from .diskspace import ensure_space
from .ps5_ftp import BLOCK, HOMEBREW, Console

APPS = 'https://prosperostore.net/api/v1/'  # the open catalogue of ProsperoStore
WORK = '/data/deckstop'
RECORD, CHANGES = 'deckstop-install.json', 'deckstop-cambios.json'
STORE = '/data/recompstore'
MANAGER = '/data/pldmgr/payloads'  # Payload Manager: repo/<id>@<source>/ and local/<name>/, each with its meta.json
FOLDER = re.compile(r'[A-Z]{4}\d{5}(?:[-_. ][\w.() -]{0,60}[\w)])?')
REPO = re.compile(r'[\w.-]+/[\w.-]+')
READERS, WRITERS, CREATE = 6, 3, 1024 ** 2  # CREATE: what making a file costs, in bytes sent
MAX_FILES, MAX_TOTAL, MAX_ELF = 50000, 120 * 1024 ** 3, 256 * 1024 ** 2
APP_PROJECTS = {'PPSA92000': 'elripalda/RecompStore'}  # apps that do not say where they come from
ELF_PROJECTS = {'recompstore-installer.elf': ('elripalda/RecompStore', 'RecompStore-Installer.elf')}
# These patch the system or start everything else. The right build depends on the firmware, so the person changes them.
DELICATE = re.compile(r'kstuff|hen(?![a-z])|shadow_?mount|elfldr|loader|pldmgr|payload.?manager|jailbreak|(?:^|[-_])jb(?:[-_.]|$)|system & jailbreak', re.I)
# Progress and settings that are already on the console win over the ones in the package.
SAVES = re.compile(r'saves?|user_?data', re.I)
GAME_DATA = re.compile(r'game|content|code|res|resources|assets|shaders?|licenses|lib|cache|captures|screenshots|sce_\w+|.*shader-?cache.*|.*-build', re.I)
SETTINGS = re.compile(r'.*\.(?:ini|cfg|toml)|(?:config|settings)\.json', re.I)
PRIVATE = re.compile(r'token|password|secret|credential|identity|prod[._ -]?keys|title[._ -]?keys', re.I)


class App:
    def __init__(self, ident, name, title, version, exact, recorded, repo):
        self.id, self.name, self.title, self.version, self.exact, self.recorded, self.repo = ident, name, title, version, exact, recorded, repo
        self.latest, self.icon, self.state = '', '', 'unknown' if repo else 'none'  # current, update, unknown, failed or none
        self.notes = ''  # what changed in the version to install
        self.package = None  # the reviewed file of the catalogue, when that is the version to install


class Payload:
    """One .elf of the payload manager. origin: 'list' (its public list), 'project', 'app' (came with a homebrew), 'manual' or ''."""

    def __init__(self, folder, name, meta, file, size):
        self.folder, self.name, self.meta, self.file, self.size = folder, name, meta, file, size
        self.version, self.latest, self.origin, self.state, self.source, self.icon, self.notes = clean(meta.get('version')), '', '', 'none', None, '', ''


def clean(value, limit=80):
    return re.sub(r'[\0-\x1f]', ' ', value).strip()[:limit] if isinstance(value, str) else ''


def _parse(data):
    try:
        found = json.loads(data.decode('utf-8-sig'))
        return found if isinstance(found, dict) else {}
    except ValueError:
        return {}


def _read(console, path, limit=1024 * 1024):
    """A small file, or b'' when it is not there."""
    try:
        return console.read(path, limit)
    except ftplib.error_perm:
        return b''


# --- versions ------------------------------------------------------------------------------------------

def _bare(tag):
    return re.sub(r'^(?:ps5[-_ ]?)?v?\.?(?=\d)', '', str(tag or '').strip(), flags=re.I).lower()


def compare(installed, latest, exact=True):
    """'current', 'update', or 'unknown' when the two names cannot be put in order."""
    a, b = _bare(installed), _bare(latest)
    if not a or not b:
        return 'unknown'
    if a == b:
        return 'current'
    plain = all(re.fullmatch(r'\d+(?:\.\d+){0,3}', value) for value in (a, b))
    if not plain and (re.sub(r'\d+', '#', a) != re.sub(r'\d+', '#', b) or not re.search(r'\d', a)):
        return 'unknown'  # "vk-285-355" and "vk-286-355" can be ordered
    x, y = ([int(number) for number in re.findall(r'\d+', value)] for value in (a, b))
    size = max(len(x), len(y))
    x, y = x + [0] * (size - len(x)), y + [0] * (size - len(y))
    if x == y:
        return 'current'
    return 'unknown' if not exact else 'update' if y > x else 'current'  # the internal number of an app often differs from the published one


def releases(repo, fetch=None):
    """{version: notes} of the newest versions in the public feed of a project, which has no hourly limit."""
    feed = (fetch or updates.fetch)(f'https://github.com/{repo}/releases.atom').decode('utf-8', 'replace')
    found = {}
    for entry in feed.split('<entry>'):
        tag = re.search(r'<link\b[^>]*href="https://github\.com/[^"/]+/[^"/]+/releases/tag/([^"]+)"', entry)
        if tag:
            notes = re.search(r'<content\b[^>]*>(.*?)</content>', entry, re.S)
            found.setdefault(clean(urllib.parse.unquote(html.unescape(tag[1]))), updates.notes_text(html.unescape(notes[1]))[:8000] if notes else '')
    return found


def tags(repo, fetch=None):
    return list(releases(repo, fetch))


def _payload_notes(item, fetch):
    """What changed in a payload, from the project its list names."""
    project = re.match(r'https://github\.com/([\w.-]+/[\w.-]+)', str(item.source.get('source') or '')) if item.origin == 'list' else None
    if project:
        found = releases(project[1], fetch)
        item.notes = next((notes for tag, notes in found.items() if _bare(tag) == _bare(item.latest)), '')


def newest(version, exact, found):
    """(tag, state). A nightly or a beta that cannot be compared with the installed version does not hide the stable ones."""
    for tag in found:
        state = compare(version, tag, exact)
        if state != 'unknown':
            return tag, state
    return (found[0], 'unknown') if found else ('', 'none')


def assets(repo, tag, fetch=None):
    """[{name, url, digest}] of one version. The page of the project answers when the hourly limit of the API is used up."""
    quoted = urllib.parse.quote(tag, safe='')
    try:
        release = json.loads((fetch or updates.fetch)(f'https://api.github.com/repos/{repo}/releases/tags/{quoted}'))
        found = [(clean(item.get('name'), 200), str(item.get('digest') or '')) for item in release.get('assets') or []]
    except (updates.RateLimited, urllib.error.HTTPError):
        page = (fetch or updates.fetch)(f'https://github.com/{repo}/releases/expanded_assets/{quoted}').decode('utf-8', 'replace')
        found = []
        for block in re.split(r'<li\b', page)[1:]:
            name, digest = re.search(r'/releases/download/[^"]+/([^"/]+)"', block), re.search(r'sha256:[0-9a-f]{64}', block)
            if name:
                found.append((urllib.parse.unquote(html.unescape(name[1])), digest[0] if digest else ''))
    return [{'name': name, 'digest': digest[7:].lower() if digest.startswith('sha256:') else '',
             'url': f'https://github.com/{repo}/releases/download/{quoted}/{urllib.parse.quote(name)}'} for name, digest in found if name]


def packages(app, found):
    """The .zip files of a version that may hold this app, the likeliest first."""
    zips = [item for item in found if item['name'].lower().endswith('.zip')]
    other = re.compile(r'windows|win64|linux|macos|android|switch|x86_64|x64|source|[-_.]src|dependenc|placeholder|builder|helper', re.I)
    zips = [item for item in zips if not other.search(item['name'])]
    main = [item for item in zips if not re.search(r'install|setup', item['name'], re.I)] or zips

    def order(item):
        return (app.id[:9] not in item['name'] and app.title not in item['name'], not re.search(r'app', item['name'], re.I), not re.search(r'ps5', item['name'], re.I))
    return sorted(main, key=order)[:3]


# --- what the console has ------------------------------------------------------------------------------

def _describe(console, ident, catalog):
    base, code = f'{HOMEBREW}/{ident}', ident[:9]
    installed, param = _parse(_read(console, base + '/recompstore-install.json')), _parse(_read(console, base + '/sce_sys/param.json'))
    names = param.get('localizedParameters') or {}
    entry = catalog.get(code) or {}
    source, listed = re.fullmatch(r'github:(.+)', str(installed.get('source') or '')), entry.get('source') if isinstance(entry.get('source'), dict) else {}
    content = clean(param.get('contentVersion'), 60)
    recorded = clean(installed.get('version'), 60) or (clean(_read(console, f'{STORE}/installed/{ident}.txt', 4096).decode('utf-8', 'replace'), 60) if ident == code else '')
    # Our note is valid until something else updates the app.
    note = _parse(_read(console, f'{base}/{RECORD}', 65536))
    own = note if note and note.get('content') == content and note.get('replaces') == recorded else None
    repo = source[1] if source else note.get('repo') or (listed.get('repo') if listed.get('type') == 'github' else APP_PROJECTS.get(code))
    known = (clean(own.get('version'), 60) if own.get('exact') else '') if own else recorded or re.sub(r'[-_. ]?(?:zip)?-?app$', '', ident[10:], flags=re.I)
    title = str(param.get('titleId') or '')
    name = clean((names.get(names.get('defaultLanguage')) or {}).get('titleName')) or clean(installed.get('name')) or clean(entry.get('name')) or ident
    return App(ident, name, title if re.fullmatch(r'[A-Z]{4}\d{5}', title) else code, known or content, bool(known), recorded, repo if REPO.fullmatch(str(repo or '')) else '')


def apps(target):
    with Console(target) as console:
        found = [entry.name for entry in console.list(HOMEBREW) if entry.folder and FOLDER.fullmatch(entry.name)]
        data = _parse(_read(console, STORE + '/catalog.json', 8 * 1024 ** 2))
    catalog = {item['id']: item for key in ('v2Apps', 'apps') for item in data.get(key) or [] if isinstance(item, dict) and isinstance(item.get('id'), str)}

    def some(part):
        with Console(target) as console:
            return [_describe(console, ident, catalog) for ident in part]
    with ThreadPoolExecutor(3) as pool:
        result = [app for part in pool.map(some, [found[i::3] for i in range(3)]) for app in part]
    return sorted(result, key=lambda app: app.name.lower())


def _digest(console, path, limit=MAX_ELF):
    digest, size = hashlib.sha256(), 0

    def receive(block):
        nonlocal size
        size += len(block)
        if size > limit:
            raise ValueError('El archivo de la PS5 es más grande de lo esperado.')
        digest.update(block)
    console.ftp.retrbinary('RETR ' + path, receive, BLOCK)
    return digest.hexdigest()


def payloads(console):
    found = []
    for kind in ('repo', 'local'):
        for entry in console.list(f'{MANAGER}/{kind}'):
            folder = f'{MANAGER}/{kind}/{entry.name}'
            if not entry.folder:
                continue
            files = console.list(folder)
            meta = _parse(_read(console, folder + '/meta.json', 65536))
            file = next((item for item in files if item.folder is False and item.name == meta.get('filename')), None)
            if file and file.name.lower().endswith('.elf'):
                found.append(Payload(folder, clean(meta.get('name')) or Path(file.name).stem, meta, file.name, file.size))
    return found


def _tree(console, folder, inside=''):
    for entry in console.list(folder + inside):
        name = f'{inside}/{entry.name}'
        if entry.folder:
            yield from _tree(console, folder, name)
        elif entry.folder is False:
            yield name, entry.size


def _find_payload_update(console, item, published, fetch):
    """Where the next version of a payload comes from. Nothing is guessed from its name alone."""
    if DELICATE.search(' '.join((item.file, item.name, Path(item.folder).name, clean(item.meta.get('category'))))):
        item.origin = 'manual'
        return
    if item.meta.get('kind') == 'repo':
        url = str(item.meta.get('source_url') or '')
        if not url.startswith('https://'):
            return
        if url not in published:
            listed = _parse((fetch or updates.fetch)(url)).get('payloads')
            published[url] = [entry for entry in listed if isinstance(entry, dict)] if isinstance(listed, list) else []
        new = next((entry for entry in published[url] if entry.get('id') == item.meta.get('id')), None)
        if new:
            item.origin, item.latest, item.source = 'list', clean(new.get('version')), new
            same = str(new.get('checksum') or '').lower() == str(item.meta.get('checksum') or '').lower()
            item.state = 'current' if same else compare(item.version, item.latest)
        return
    project = ELF_PROJECTS.get(item.file.lower())
    if project:
        repo, name = project
        latest, notes = next(iter(releases(repo, fetch).items()))
        new = next((asset for asset in assets(repo, latest, fetch) if asset['name'] == name and asset['digest']), None)
        if new:
            item.origin, item.latest, item.source, item.notes = 'project', latest, new, notes
            item.state = 'current' if _digest(console, f'{item.folder}/{item.file}') == new['digest'] else 'update'
        return
    # It is the same file a homebrew had before its last update: the app now brings a newer one.
    for app in console.list(WORK + '/anterior'):
        for name, size in _tree(console, f'{WORK}/anterior/{app.name}') if app.folder else ():
            if name.rsplit('/', 1)[1] == item.file and size == item.size and _digest(console, f'{WORK}/anterior/{app.name}{name}') == _digest(console, f'{item.folder}/{item.file}'):
                current = f'{HOMEBREW}/{app.name}{name}'
                if any(entry.name == item.file for entry in console.list(current.rsplit('/', 1)[0])):
                    item.origin, item.source, item.state = 'app', current, 'update'
                return


def reviewed(entry, title):
    """(project, version, file) of a catalogue entry. The file has to be in a release of the project the catalogue names."""
    repo, url, digest = str(entry.get('source_repo')).removeprefix('https://github.com/'), str(entry.get('artifact_url')), str(entry.get('sha256')).lower()
    if entry.get('status') != 'available' or entry.get('format') != 'zip' or entry.get('titleid') != title or not REPO.fullmatch(repo) \
            or not url.lower().startswith(f'https://github.com/{repo}/releases/download/'.lower()) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('El catálogo no trae una descarga que se pueda comprobar.')
    return repo, clean(entry.get('tag'), 60) or clean(entry.get('version'), 60), {'name': clean(entry.get('name')) or title, 'url': url, 'digest': digest}


def _same_name(one, other):
    one, other = (re.sub(r'[\W_]', '', text.lower()) for text in (one, other))
    return min(len(one), len(other)) > 2 and (one in other or other in one)


def _from_catalog(found, fetch, cancel):
    """Fill in the project and the reviewed version of the apps the catalogue knows. An app that is not there, or comes from another project, is left as it was."""
    ask = lambda name: _parse((fetch or updates.fetch)(APPS + name, 16 * 1024 ** 2))
    try:
        listed = ask('index.json').get('apps')
    except (OSError, ValueError):
        return
    entries = {}
    for entry in listed if isinstance(listed, list) else []:
        if isinstance(entry, dict) and entry.get('status') == 'available' and re.fullmatch(r'[A-Z]{4}\d{5}(?:-[\w.-]+)?', str(entry.get('id'))):
            entries.setdefault(entry.get('titleid'), []).append(entry)

    def look(app):
        for listed in entries.get(app.title, ()):
            # Two projects can use the same identifier: without a known project, the name has to agree too.
            if not app.repo and not _same_name(app.name, clean(listed.get('name'))):
                continue
            ports.check_cancel(cancel)
            try:
                entry = ask(f'apps/{listed["id"]}.json')
                repo, version, package = reviewed(entry, app.title)
            except (OSError, ValueError):
                continue
            if app.repo and app.repo.lower() != repo.lower():
                continue
            state = compare(app.version, version, app.exact)
            if state == 'unknown' and not app.exact and compare(app.version, entry.get('content_version')) == 'update':
                state = 'update'  # what the console has is older than what that package says of itself
            app.repo, app.latest, app.state, app.package = app.repo or repo, version, state, package
            app.notes = updates.notes_text(entry.get('release_notes'))[:8000]
            return
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(look, [app for app in found if app.title in entries]))


def check(target, progress=lambda text: None, cancel=None, fetch=None):
    """{'apps', 'payloads', 'previous'}: what is installed, what is new, and what can go back."""
    progress('Buscando los homebrews de la PS5')
    found = apps(target)
    progress('Buscando en el catálogo')
    _from_catalog(found, fetch, cancel)
    # The project itself is asked when the catalogue does not settle it.
    pending = [app for app in found if app.repo and (not app.package or app.state == 'unknown')]
    projects = list(dict.fromkeys(app.repo for app in pending))
    done = 0

    def ask(repo):
        nonlocal done
        ports.check_cancel(cancel)
        try:
            return releases(repo, fetch)
        except (OSError, ValueError):
            return None
        finally:
            done += 1
            progress(f'Buscando versiones nuevas: {done} de {len(projects)}')
    with ThreadPoolExecutor(6) as pool:
        published = dict(zip(projects, pool.map(ask, projects)))
    for app in pending:
        answer = published[app.repo]
        latest, state = ('', 'failed') if answer is None else newest(app.version, app.exact, list(answer))
        if not app.package or state in ('current', 'update'):
            app.latest, app.state, app.package, app.notes = latest, state, None, (answer or {}).get(latest, '')
    progress('Comprobando los archivos .elf de la PS5')
    with Console(target, 30) as console:
        elves, lists = payloads(console), {}
        for item in elves:
            ports.check_cancel(cancel)
            try:
                _find_payload_update(console, item, lists, fetch)
            except (updates.RateLimited, urllib.error.URLError, ValueError, StopIteration, TimeoutError):
                item.state = 'failed'
            if item.state == 'update' and not item.notes:
                try:
                    _payload_notes(item, fetch)
                except (OSError, ValueError):
                    pass  # the update does not depend on its notes
        names = {app.id: app.name for app in found}
        previous = [(entry.name, names[entry.name]) for entry in console.list(WORK + '/anterior') if entry.folder and entry.name in names]
        by_key = {_key(item): item for item in elves}
        previous += [('elf/' + entry.name, by_key[entry.name].name) for entry in console.list(WORK + '/anterior-elf') if entry.folder and entry.name in by_key]
    return {'apps': found, 'payloads': elves, 'previous': previous}


# --- changing files on the console ---------------------------------------------------------------------

def _parent(name):
    return name.rpartition('/')[0]


class Folders:
    """Makes each folder once."""

    def __init__(self, console):
        self.console, self.made = console, set()

    def make(self, folder):
        if folder not in self.made:
            self.console.make_folders(folder)
            self.made.add(folder)


def _exists(console, folder):
    return any(entry.name == folder.rpartition('/')[2] and entry.folder for entry in console.list(_parent(folder)))


class Crew:
    """The same connection and a few more beside it, all open before any file moves. A console that takes fewer gets fewer."""

    def __init__(self, target, console, count):
        self.consoles, self.stopped = [console], threading.Event()
        while len(self.consoles) < count:
            try:
                self.consoles.append(Console(target, 60))
            except ValueError:
                break

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for console in self.consoles[1:]:
            console.ftp.close()

    def check(self):
        if self.stopped.is_set():
            raise InterruptedError

    def share(self, items, work, count=READERS):
        """Hand out `items` among the connections. The first failure stops them all, and is the one raised."""
        queue, lock, problems = iter(list(items)), threading.Lock(), []

        def run(console):
            while not self.stopped.is_set():
                with lock:
                    item = next(queue, None)
                if item is None:
                    return
                try:
                    work(console, item)
                except BaseException as error:
                    with lock:
                        problems.append(error)
                    self.stopped.set()
        consoles = self.consoles[:count]
        with ThreadPoolExecutor(len(consoles)) as pool:
            list(pool.map(run, consoles))
        if problems:
            raise problems[0]


def _remove_tree(console, folder, crew=None):
    if not _exists(console, folder):
        return
    files, folders = [], []

    def visit(where):
        folders.append(where)
        for entry in console.list(where):
            if entry.folder:
                visit(f'{where}/{entry.name}')
            else:
                files.append(where + '/' + entry.name)
    visit(folder)
    if crew:
        crew.share(files, lambda client, name: client.remove(name))
    else:
        for name in files:
            console.remove(name)
    for empty in reversed(folders):
        console.remove_folder(empty)


def _undo(console, base, old):
    """Put back what an interrupted swap had moved away."""
    for name, _size in list(_tree(console, old)):
        if any(entry.name == name.rpartition('/')[2] for entry in console.list(base + _parent(name))):
            console.remove(base + name)
        console.rename(old + name, base + name)
    _remove_tree(console, old)


def _swap(target, console, base, new, old, incoming, outgoing=()):
    """Move `incoming` from `new` to `base` and what they replace, plus `outgoing`, to `old`. All or nothing. Returns the names that were not there."""
    folders, plan, listed = Folders(console), [], {}
    for name in incoming:
        where = _parent(name)
        if where not in listed:
            listed[where] = {entry.name: entry for entry in console.list(base + (where and '/' + where))}
        current = listed[where].get(name.rpartition('/')[2])
        if current and current.folder is not False:
            raise ValueError(f'La versión instalada tiene una estructura distinta: {name}')
        plan.append((name, bool(current)))
    for name, replaces in [*plan, *((name, True) for name in outgoing)]:
        folders.make(base + ('/' + _parent(name) if _parent(name) else ''))
        if replaces:
            folders.make(old + ('/' + _parent(name) if _parent(name) else ''))
    added = []
    try:
        for name in outgoing:
            console.rename(f'{base}/{name}', f'{old}/{name}')
        for name, replaces in plan:
            if replaces:
                console.rename(f'{base}/{name}', f'{old}/{name}')
            else:
                added.append(name)
            console.rename(f'{new}/{name}', f'{base}/{name}')
    except (OSError, EOFError, ftplib.Error) as error:
        try:
            with Console(target, 60) as again:
                for name in added:
                    try:
                        again.remove(f'{base}/{name}')
                    except ftplib.error_perm:
                        pass  # it had not been moved yet
                _undo(again, base, old)
        except (OSError, EOFError, ValueError, ftplib.Error):
            raise ValueError('El cambio se cortó a la mitad. Buscar actualizaciones y volver a intentarlo para repararlo. Las partidas no se tocaron.') from None
        raise ValueError(f'No se pudo cambiar y quedó como estaba. {_reason(error)}') from None
    return added


def _reason(error):
    if isinstance(error, ftplib.Error):
        return 'La PS5 se quedó sin espacio.' if re.search(r'no space', str(error), re.I) else f'La PS5 respondió: {str(error)[:120]}'
    return str(error) if isinstance(error, ValueError) else 'Se cortó la conexión con la PS5.'


def _keep(console, old, previous, added, crew=None):
    """The change is done: keep the replaced files, and do not report a failure if tidying up fails."""
    try:
        _remove_tree(console, previous, crew)
        if _exists(console, old):
            _write(console, f'{old}/{CHANGES}', json.dumps({'added': added}).encode())
            Folders(console).make(_parent(previous))
            console.rename(old, previous)
    except (OSError, EOFError, ftplib.Error):
        pass


def _write(console, path, data):
    console.write(path, io.BytesIO(data), lambda _size: None)


def running(console, titles):
    """Whether one of these titles is open, according to the ShadowMount log. False too when there is no log."""
    try:
        log = _read(console, '/data/shadowmount/debug.log', 64 * 1024 ** 2).decode('utf-8', 'replace')
    except ValueError:
        return False
    opened = set()
    for line in log.splitlines():
        if re.search(r'\] ShadowMount\+ v', line):
            opened.clear()
        elif started := re.search(r'\[GAME\] started: (\w+)', line):
            opened.add(started[1])
        elif ended := re.search(r'\[GAME\] finalizing stopped application: (\w+)|game stopped: pid=\d+ title=(\w+)', line):
            opened.discard(ended[1] or ended[2])
    return bool(opened & set(titles))


def _closed(console, app):
    if running(console, (app.id[:9], app.title)):
        raise ValueError(f'Cerrar {app.name} en la PS5 y probar otra vez.')


def belongs_to_person(name):
    *folders, file = name.split('/')
    for folder in folders:
        if SAVES.fullmatch(folder):
            return True
        if GAME_DATA.fullmatch(folder):
            return False
    return bool(SETTINGS.fullmatch(file) or PRIVATE.search(file))


# --- homebrew apps -------------------------------------------------------------------------------------

def contents(archive, app):
    """({path in the app: entry}, internal version) of a .zip, or ValueError when it is not this app."""
    entries, total = {}, 0
    for entry in archive.infolist():
        name = entry.filename
        if entry.is_dir():
            continue
        if entry.external_attr >> 16 & 0xf000 == 0xa000 or entry.flag_bits & 1:
            raise ValueError('El paquete contiene enlaces o una contraseña y no se puede instalar.')
        if len(name) > 400 or re.search(r'[\0-\x1f\\]', name) or any(part in ('', '.', '..') for part in name.split('/')) or name in entries:
            raise ValueError('El paquete tiene rutas inseguras o repetidas.')
        entries[name] = entry
        total += entry.file_size
        if len(entries) > MAX_FILES or total > MAX_TOTAL:
            raise ValueError('El contenido del paquete es demasiado grande.')
    ending = 'sce_sys/param.json'
    roots = [name[:-len(ending)] for name in entries if name == ending or name.endswith('/' + ending)]
    roots = sorted((root for root in roots if root + 'eboot.bin' in entries), key=lambda root: root.count('/'))
    if not roots or len(roots) > 1 and roots[0].count('/') == roots[1].count('/'):
        raise ValueError('El paquete no tiene un homebrew de PS5.')
    root = roots[0]
    param = _parse(archive.read(entries[root + ending])) if entries[root + ending].file_size < 1024 ** 2 else {}
    folder = root.rstrip('/').rpartition('/')[2]
    if param.get('titleId') not in (app.title, app.id[:9]) and folder not in (app.id, app.id[:9]):
        raise ValueError('El paquete es de otra aplicación.')
    return {name[len(root):]: entry for name, entry in entries.items() if name.startswith(root) and name[len(root):] != RECORD}, clean(param.get('contentVersion'), 60)


def _intact(console, path, entry, moved):
    """Whether the console has exactly this file of the package."""
    crc, size = 0, 0

    def receive(block):
        nonlocal crc, size
        crc, size = zlib.crc32(block, crc), size + len(block)
        moved(len(block))
    console.each(path, receive)
    return size == entry.file_size and crc == entry.CRC


def install(target, app, archive, version, progress=lambda text: None, cancel=None, new=False):
    """Replace the program files of an installed app with the ones of a checked .zip, or add it as a new one."""
    base, staged, old, previous = (f'{folder}/{app.id}' for folder in (HOMEBREW, WORK + '/nuevo', WORK + '/cambio', WORK + '/anterior'))
    started = False
    with zipfile.ZipFile(archive) as package:
        files, content = contents(package, app)
        try:
            with Console(target, 60) as console, Crew(target, console, READERS) as crew:
                lock = threading.Lock()

                def counter(total, tell):
                    done = 0

                    def moved(size):
                        nonlocal done
                        ports.check_cancel(cancel)
                        crew.check()
                        with lock:
                            done += size
                            progress(tell(min(done * 100 // (total or 1), 100)))
                    return moved
                _closed(console, app)
                if _exists(console, old):
                    _undo(console, base, old)
                if new and any(entry.name.startswith(app.title) for entry in console.list(HOMEBREW)):
                    raise ValueError('Ya hay un homebrew con ese identificador en la PS5. Buscar otra vez.')
                if not new and not _exists(console, base):
                    raise ValueError('Esa aplicación ya no está en la PS5. Buscar otra vez.')
                started, folders, same = True, Folders(console), set()
                _remove_tree(console, staged, crew)
                there = {} if new else {name[1:]: size for name, size in _tree(console, base)}
                alike = [name for name, entry in files.items() if there.get(name) == entry.file_size and not belongs_to_person(name)]
                compared = counter(sum(files[name].file_size + 1 for name in alike), lambda share: f'Comparando {app.name}: {share} %')

                def compare_file(client, name):
                    if _intact(client, f'{base}/{name}', files[name], compared):
                        same.add(name)
                    compared(1)
                crew.share(alike, compare_file)
                sending = [name for name in files if name not in same and not (name in there and belongs_to_person(name))]
                size = sum(files[name].file_size for name in sending)
                free = console.free()
                if free is not None and free < size:
                    raise ValueError('No hay espacio suficiente en la PS5.')
                folders.make(staged)
                for name in sending:
                    if _parent(name):
                        folders.make(f'{staged}/{_parent(name)}')
                moved = counter(2 * size + CREATE * len(sending), lambda share: f'Copiando {app.name}: {share} %')

                def copy(client, name):
                    with package.open(files[name]) as source:  # reading it whole checks its CRC
                        client.write(f'{staged}/{name}', source, moved)
                    if not _intact(client, f'{staged}/{name}', files[name], moved):
                        raise ValueError('Un archivo llegó dañado a la PS5. No se cambió nada: probar otra vez.')
                    moved(CREATE)
                crew.share(sending, copy, WRITERS)
                _write(console, f'{staged}/{RECORD}', json.dumps({'format': 1, 'version': version, 'exact': True, 'content': content, 'replaces': app.recorded, 'repo': app.repo}).encode())
                if new:
                    ports.check_cancel(cancel)
                    console.rename(staged, base)
                    app.version, app.exact, app.state = version, True, 'current'
                    return
                # Copying can take a while: decide with what the console has now.
                there = {name[1:] for name, _size in _tree(console, base)}
                if not same <= there:
                    raise ValueError('La versión instalada cambió mientras se copiaba. Probar otra vez.')
                incoming = [name for name in sending if not (name in there and belongs_to_person(name))]
                _closed(console, app)
                ports.check_cancel(cancel)
                progress(f'Aplicando la actualización de {app.name}')
                added = _swap(target, console, base, staged, old, [*incoming, RECORD])
                _keep(console, old, previous, added, crew)
        finally:
            if started:
                _tidy(target, staged)
    app.version, app.exact, app.state = version, True, 'current'


def _tidy(target, folder):
    try:
        with Console(target, 60) as console, Crew(target, console, WRITERS) as crew:
            _remove_tree(console, folder, crew)
    except (OSError, EOFError, ValueError, ftplib.Error):
        pass


def _download(asset, folder, limit, progress, cancel):
    path = Path(folder) / 'paquete'

    def received(done, total):
        if total and done <= BLOCK:  # once, with the first block
            ensure_space(total, path.parent)
        progress(f'Descargando {asset["name"]}: {done // 10 ** 6} de {total // 10 ** 6} MB' if total else f'Descargando {asset["name"]}: {done // 10 ** 6} MB')
    ports.download(asset['url'], path, limit, received, cancel)
    if asset['digest'] and ports.sha256_file(path) != asset['digest']:
        raise ValueError('La suma SHA-256 no coincide con la publicada; no se instaló.')
    return path


def update_app(target, app, work, progress=lambda text: None, cancel=None, fetch=None):
    candidates = [app.package] if app.package else packages(app, assets(app.repo, app.latest, fetch))
    if not candidates:
        raise ValueError('Esa versión no publica un .zip para PS5.')
    work.mkdir(parents=True, exist_ok=True)
    problem = None
    for asset in candidates:
        with tempfile.TemporaryDirectory(prefix='ps5-', dir=work) as folder:
            path = _download(asset, folder, ports.MAX_DOWNLOAD, progress, cancel)
            try:
                with zipfile.ZipFile(path) as package:
                    contents(package, app)
            except (ValueError, zipfile.BadZipFile) as error:
                problem = problem or (error if isinstance(error, ValueError) else ValueError('El paquete está dañado.'))
                continue
            return install(target, app, path, app.latest, progress, cancel)
    raise problem


# --- payloads ------------------------------------------------------------------------------------------

def _key(item):
    return '-'.join(item.folder.split('/')[-2:])


def update_payload(target, item, work, progress=lambda text: None, cancel=None):
    if item.state != 'update' or item.origin not in ('list', 'project', 'app'):
        raise ValueError('Ese archivo no se puede actualizar desde acá.')
    work.mkdir(parents=True, exist_ok=True)
    meta, name = dict(item.meta), item.file
    with tempfile.TemporaryDirectory(prefix='ps5-', dir=work) as folder:
        if item.origin == 'app':
            with Console(target, 60) as console:
                data = console.read(item.source, MAX_ELF)
        else:
            asset = item.source
            if item.origin == 'list':
                name = clean(asset.get('filename'), 200)
                asset = {'name': item.name, 'url': str(asset.get('url')), 'digest': str(asset.get('checksum') or '').lower()}
                if not re.fullmatch(r'[\w.() -]+\.elf', name, re.I):
                    raise ValueError('La lista publica un archivo que no es un .elf.')
                meta.update({key: item.source[key] for key in ('name', 'version', 'checksum', 'last_update', 'url', 'source', 'source_direct', 'category', 'description') if isinstance(item.source.get(key), str)})
            if not re.fullmatch(r'[0-9a-f]{64}', asset['digest']):
                raise ValueError('El archivo publicado no trae una suma para comprobarlo.')
            data = _download(asset, folder, MAX_ELF, progress, cancel).read_bytes()
    if data[:4] != b'\x7fELF':
        raise ValueError('El archivo descargado no es un .elf.')
    meta.update(filename=name, installed_at=datetime.now().astimezone().strftime('%Y-%m-%dT%H:%M:%S%z'))
    key = _key(item)
    staged, old, previous = f'{WORK}/nuevo/elf-{key}', f'{WORK}/cambio-elf/{key}', f'{WORK}/anterior-elf/{key}'
    try:
        with Console(target, 60) as console:
            if _exists(console, old):
                _undo(console, item.folder, old)
            if item.file not in {entry.name for entry in console.list(item.folder)}:
                raise ValueError('La lista cambió. Buscar otra vez.')
            _remove_tree(console, staged)
            Folders(console).make(staged)
            progress(f'Copiando {item.name}')
            _write(console, f'{staged}/{name}', data)
            _write(console, f'{staged}/meta.json', json.dumps(meta, indent=2, ensure_ascii=False).encode())
            if _digest(console, f'{staged}/{name}') != hashlib.sha256(data).hexdigest():
                raise ValueError('Un archivo llegó dañado a la PS5. No se cambió nada: probar otra vez.')
            ports.check_cancel(cancel)
            added = _swap(target, console, item.folder, staged, old, [name, 'meta.json'], [item.file] if name != item.file else [])
            _keep(console, old, previous, added)
    finally:
        _tidy(target, staged)
    item.file, item.meta, item.size, item.version, item.state = name, meta, len(data), item.latest, 'current'


# --- going back ----------------------------------------------------------------------------------------

def restore(target, key, app=None, folder=''):
    """Put back the version that was there before the last update."""
    if app:
        base, previous, old = f'{HOMEBREW}/{app.id}', f'{WORK}/anterior/{app.id}', f'{WORK}/cambio/{app.id}'
    else:
        base, previous, old = folder, f'{WORK}/anterior-elf/{key}', f'{WORK}/cambio-elf/{key}'
    with Console(target, 60) as console:
        if app:
            _closed(console, app)
        if _exists(console, old):
            _undo(console, base, old)
        files = [name[1:] for name, _size in _tree(console, previous)]
        if not files:
            raise ValueError('Ya no está la versión anterior.')
        changes = _parse(_read(console, f'{previous}/{CHANGES}')) if CHANGES in files else {'added': [RECORD]}
        there = {name[1:] for name, _size in _tree(console, base)}
        added = [name for name in changes.get('added') or [] if name in there and name not in files]
        _swap(target, console, base, previous, old, [name for name in files if name != CHANGES], added)
        try:
            _remove_tree(console, old)
            _remove_tree(console, previous)
        except (OSError, EOFError, ftplib.Error):
            pass
