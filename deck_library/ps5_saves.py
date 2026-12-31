"""Copies of the saved games of a PS5, kept on this Deck and apart for each user. Nothing here changes the console.

The save of a PS5 or PS4 game is an encrypted image that only its console can open: it is kept as it is. Homebrew apps keep
theirs in their own folder, the same for every user. Each copy is a folder of its own that is never modified, and the files
that did not change share their space with the copy before.
"""
import datetime
import ftplib
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import ports, ps5_updates
from .ps5_ftp import HOMEBREW, Console

USERS, NAMES = '/user/home', '/system_data/priv/mms/app.db'
USER, TITLE = re.compile(r'[0-9a-f]{8}'), re.compile(r'[A-Z]{4}\d{5}')
KINDS = (('PS5', 'savedata_prospero'), ('PS4', 'savedata'))
TWIN = re.compile(r'(?:sdimg_)?sce_bu_')  # the second copy the console keeps of the same save
SAVE_FOLDER = re.compile(r'saves?', re.I)
# Game data and caches: big, and never where a port keeps progress.
SKIP = re.compile(r'game|content|code|res|resources|assets|shaders?|licenses|lib|cache|captures|screenshots|sce_\w+|.*shader-?cache.*|.*-build', re.I)
VERSION = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{8}')
MAX_FILE, MAX_ICON, RESERVE = 4 * 1024 ** 3, 8 * 1024 ** 2, 1024 ** 3
CHANGED = 'La partida cambió mientras se copiaba. Cerrar el juego en la PS5 y probar otra vez.'


class File:
    def __init__(self, path, remote, entry, save='', date=''):
        self.path, self.remote, self.size, self.save = path, remote, entry.size, save
        self.stamp = f'{entry.size}|{entry.modified}|{date}'


class Game:
    """The saved games of one user in one game, or those of a homebrew app when `user` is empty."""

    def __init__(self, user, owner, ident, name, platform, files, date=''):
        self.user, self.owner, self.ident, self.name, self.platform, self.date = user, owner, ident, name, platform, date
        self.measure(files)

    def measure(self, files):
        self.saves, self.size, self.signature = len({file.save for file in files}), sum(file.size for file in files), signature(files)

    @property
    def key(self):
        return f'{"usuario-" + self.user if self.user else "homebrew"}/{self.ident}'


def signature(files):
    return hashlib.sha256(json.dumps(sorted([file.path, file.stamp] for file in files)).encode()).hexdigest()


def clean(value, limit=160):
    return re.sub(r'[\x00-\x1f]', ' ', value).strip()[:limit] if isinstance(value, str) else ''


def _rows(console, path, work):
    """Rows of a database of the console. A copy is opened, never the original. Without it there is only less to show."""
    try:
        data = console.read(path, 64 * 1024 ** 2)
    except ftplib.error_perm:
        return []
    with tempfile.TemporaryDirectory(prefix='deck-library-ps5-') as folder:
        copy = Path(folder, 'datos.db')
        copy.write_bytes(data)
        base = sqlite3.connect(copy)
        base.row_factory = sqlite3.Row
        try:
            return [dict(item) for item in work(base)]
        except sqlite3.Error:
            return []
        finally:
            base.close()


def _details(console, user, folder):
    return _rows(console, f'/system_data/{folder}/{user}/db/user/savedata.db', lambda base: base.execute(
        'SELECT title_id,dir_name,main_title,sub_title,detail,user_param,blocks,free_blocks,size_kib,system_blocks,mtime FROM savedata').fetchall())


def _names(console):
    def read(base):
        tables = [item[0] for item in base.execute("SELECT name FROM sqlite_master WHERE type='table' AND (name='tbl_contentinfo' OR name GLOB 'tbl_iconinfo_[0-9]*') ORDER BY name")]
        return [item for table in tables for item in base.execute(f'SELECT titleId,titleName FROM {table}')]
    found = {}
    for item in _rows(console, NAMES, read):
        if clean(item['titleName']):
            found.setdefault(item['titleId'], clean(item['titleName']))
    return found


def _user_files(console, user, folder, title, known):
    """The second copy of a save only counts when the first is not there."""
    base = f'{USERS}/{user}/{folder}/{title}'
    entries = [entry for entry in console.list(base) if entry.folder is False]
    there, dates = {entry.name for entry in entries}, {item['dir_name']: item['mtime'] for item in known if item['title_id'] == title}
    found = []
    for entry in entries:
        if TWIN.match(entry.name) and entry.name.replace('sce_bu_', '', 1) in there:
            continue
        save = re.sub(r'\.bin$', '', entry.name.removeprefix('sdimg_'))
        found.append(File('partidas/' + entry.name, f'{base}/{entry.name}', entry, save, dates.get(save, '')))
    return found


def _homebrew_files(console, ident):
    base, found = f'{HOMEBREW}/{ident}', []

    def look(folder, depth, inside):
        for entry in console.list(folder):
            path = f'{folder}/{entry.name}'
            if entry.folder:
                if inside:
                    if depth < 12:
                        look(path, depth + 1, True)
                elif SAVE_FOLDER.fullmatch(entry.name):
                    look(path, depth + 1, True)
                elif depth < 3 and not entry.name.startswith('.') and not SKIP.fullmatch(entry.name):
                    look(path, depth + 1, False)
            elif inside and entry.folder is False and not ps5_updates.PRIVATE.search(entry.name):
                found.append(File('partidas/' + path[len(base) + 1:], path, entry, path))
    look(base, 0, False)
    return found


def _files(console, game):
    if not game.user:
        return _homebrew_files(console, game.ident), []
    folder = dict(KINDS)[game.platform]
    known = _details(console, game.user, folder)
    return _user_files(console, game.user, folder, game.ident, known), [item for item in known if item['title_id'] == game.ident]


def _pictures(console, game):
    base = f'{USERS}/{game.user}/{dict(KINDS)[game.platform]}_meta/user/{game.ident}'
    return [File('iconos/' + entry.name, f'{base}/{entry.name}', entry, entry.name.removesuffix('_icon0.png'))
            for entry in console.list(base) if entry.folder is False and entry.name.endswith('_icon0.png') and 0 < entry.size <= MAX_ICON]


def look(target, progress=lambda text: None, cancel=None):
    """[(user id, user name, [games])], and at the end ('', '', [homebrew apps]) when they have saved games."""
    with Console(target) as console:
        users = []
        for entry in console.list(USERS):
            if entry.folder and USER.fullmatch(entry.name):
                try:
                    name = clean(console.read(f'{USERS}/{entry.name}/username.dat', 4096).split(b'\0')[0].decode('utf-8', 'replace'), 40)
                except ftplib.error_perm:
                    name = ''
                users.append((entry.name, name or f'Usuario {entry.name}'))
        names = _names(console)
        apps = [entry.name for entry in console.list(HOMEBREW) if entry.folder and ps5_updates.FOLDER.fullmatch(entry.name)]

    def read(user):
        ident, owner = user
        games = []
        with Console(target) as console:
            for platform, folder in KINDS:
                known = _details(console, ident, folder)
                for entry in console.list(f'{USERS}/{ident}/{folder}'):
                    ports.check_cancel(cancel)
                    files = _user_files(console, ident, folder, entry.name, known) if entry.folder and TITLE.fullmatch(entry.name) else []
                    if files:
                        own = sorted((item for item in known if item['title_id'] == entry.name), key=lambda item: item['mtime'], reverse=True)
                        other = next((clean(item['main_title']) for item in own if clean(item['main_title'])), '')
                        games.append(Game(ident, owner, entry.name, names.get(entry.name) or ' · '.join(filter(None, (entry.name, other))), platform, files, own[0]['mtime'] if own else ''))
        return ident, owner, sorted(games, key=lambda game: game.name.casefold())

    def own(part):
        games = []
        with Console(target) as console:
            for ident in part:
                ports.check_cancel(cancel)
                files = _homebrew_files(console, ident)
                if files:
                    games.append(Game('', '', ident, ps5_updates._describe(console, ident, {}).name, 'Homebrew', files))
        return games
    progress('Leyendo las partidas de cada usuario')
    with ThreadPoolExecutor(3) as pool:
        found = [user for user in pool.map(read, users) if user[2]]
        progress('Leyendo las partidas de los homebrews')
        shared = sorted((game for part in pool.map(own, [apps[i::3] for i in range(3)]) for game in part), key=lambda game: game.name.casefold())
    return found + ([('', '', shared)] if shared else [])


def icons(target, games, folder):
    """One picture for each game, the lightest one. It is read once."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def some(part):
        try:
            with Console(target) as console:
                for game in part:
                    best = min(_pictures(console, game), key=lambda file: file.size, default=None)
                    if best:
                        data = console.read(best.remote, MAX_ICON)
                        if data[:4] == b'\x89PNG':
                            path = folder / f'{game.ident}-{best.size}.png'
                            path.with_suffix('.part').write_bytes(data)
                            path.with_suffix('.part').replace(path)
        except (OSError, EOFError, ValueError, ftplib.Error):
            pass  # a picture is never a reason to fail
    missing = [game for game in games if game.user and not any(folder.glob(game.ident + '-*.png'))]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(some, [missing[i::3] for i in range(3)]))


# --- the copies ----------------------------------------------------------------------------------------

def _digest(path):
    with open(path, 'rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def _content(files):
    return sorted([file['path'], file['sha256']] for file in files)


def verify(folder):
    """The details of one copy. Fails when a file is missing or damaged."""
    value = json.loads(Path(folder, 'version.json').read_text(encoding='utf-8'))
    for file in value['files']:
        try:
            right = _digest(Path(folder, 'archivos', file['path'])) == file['sha256']
        except OSError:
            right = False
        if not right:
            raise ValueError(f'Un archivo de la copia está dañado: {file["path"]}')
    return value


def copies(root, game):
    """[(folder, details)] of the copies of a game, the newest first."""
    found = []
    for folder in Path(root, game.key).glob('*'):
        if VERSION.fullmatch(folder.name):
            try:
                found.append((folder, json.loads((folder / 'version.json').read_text(encoding='utf-8'))))
            except (OSError, ValueError):
                continue
    return sorted(found, key=lambda pair: pair[1].get('created', ''), reverse=True)


def state(root, game):
    """'none', 'current' or 'changed', without downloading anything."""
    if not copies(root, game):
        return 'none'
    try:
        return 'current' if Path(root, game.key, 'visto').read_text() == game.signature else 'changed'
    except OSError:
        return 'changed'


def backup(target, root, game, progress=lambda text: None, cancel=None):
    """Keep the saved games of one user in one game as a new copy. True when there was something new."""
    base = Path(root, game.key)
    previous = next(iter(copies(root, game)), None)
    old = {file['path']: file for file in previous[1]['files']} if previous else {}
    with Console(target, 30) as console:
        before, known = _files(console, game)
        if not before:
            raise ValueError('Ya no hay partidas de ese juego en la PS5.')
        if any(file.size > MAX_FILE for file in before):
            raise ValueError('Una partida supera el límite de 4 GB para copiarla.')
        saves = {file.save for file in before}
        files = before + ([file for file in _pictures(console, game) if file.save in saves] if game.user else [])
        kept = {}
        for file in files:
            entry = old.get(file.path)
            if entry and entry['stamp'] == file.stamp:
                source = previous[0] / 'archivos' / file.path
                if source.is_file() and _digest(source) == entry['sha256']:
                    kept[file.path] = source
        base.mkdir(parents=True, exist_ok=True)
        need = sum(file.size for file in files if file.path not in kept) + RESERVE
        if shutil.disk_usage(base).free < need:
            raise NoSpace(f'No hay espacio en la Deck para la copia: hacen falta {need / 10 ** 9:.1f} GB libres.')
        now = datetime.datetime.now(datetime.timezone.utc)
        ident = now.strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)
        draft = base / f'.{ident}.pendiente'
        total, done, shown = sum(file.size for file in files) or 1, 0, -1
        try:
            entries = []
            for file in files:
                path = draft / 'archivos' / file.path
                path.parent.mkdir(parents=True, exist_ok=True)
                if file.path in kept:
                    try:
                        os.link(kept[file.path], path)
                    except OSError:  # some disks cannot share a file
                        shutil.copyfile(kept[file.path], path)
                    entries.append(old[file.path])
                    done += file.size
                    continue
                digest, size = hashlib.sha256(), 0
                with path.open('xb') as out:
                    def receive(block):
                        nonlocal done, size, shown
                        ports.check_cancel(cancel)
                        out.write(block)
                        digest.update(block)
                        size += len(block)
                        done += len(block)
                        percent = min(100, 100 * done // total)
                        if percent != shown:
                            shown = percent
                            progress(f'Copiando {game.name}: {percent} %')
                    console.each(file.remote, receive)
                if size != file.size:
                    raise ValueError(CHANGED)
                entries.append({'path': file.path, 'size': size, 'sha256': digest.hexdigest(), 'stamp': file.stamp})
            if signature(_files(console, game)[0]) != signature(before):
                raise ValueError(CHANGED)
            created = not previous or _content(entries) != _content(previous[1]['files'])
            if not created:
                try:
                    verify(previous[0])
                except (OSError, ValueError):
                    created = True  # the last copy is damaged: keep the new one
            if created:
                details = {'format': 1, 'created': now.isoformat(), 'device': 'ps5', 'user': {'id': game.user, 'name': game.owner}, 'app': {'id': game.ident, 'name': game.name, 'platform': game.platform},
                           'saves': [item for item in known if item['dir_name'] in saves], 'files': entries}
                (draft / 'version.json').write_text(json.dumps(details, ensure_ascii=False, indent=1), encoding='utf-8')
                verify(draft)
                draft.rename(base / ident)  # a copy exists only once it is complete
        finally:
            shutil.rmtree(draft, ignore_errors=True)
    game.measure(before)
    (base / 'visto').write_text(game.signature)
    return created


class NoSpace(ValueError):
    pass
