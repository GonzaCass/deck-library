"""Games, BIOS files, Switch keys and firmware of this Deck for the emulators and ports of a PS5 on the same network.

Everything is copied only when the person asks. Nothing on the console is replaced, and nothing here shows or records what a key file holds.
"""
import ftplib
import io
import json
import re
import secrets
import struct
import zipfile
from pathlib import Path

from . import game_files, ports
from .ps5_ftp import HOMEBREW, Console
from .ps5_rules import (BIOS_SIZE, CONSOLES, EMULATORS, PORT_SYSTEMS, PORTS, PROJECTS, TRACKS, big_endian, check, choose_bios, playable)

STAGE = '/data/deckstop/juegos'  # the same work folder as Deckstop, on the same disk as the games
APP = re.compile(r'([A-Z]{4}\d{5})(?:[-_. ][\w.() -]{0,60}[\w)])?')  # some tools add a version to the folder
MAX_KEYS, MAX_FIRMWARE, MAX_FIRMWARE_FILES = 1024 * 1024, 2 * 1024 ** 3, 2000


class File:
    """A file of this Deck, or one inside a .zip."""

    def __init__(self, path, system, name='', bios=None, member=''):
        self.path, self.system, self.bios, self.member = Path(path), system, bios, member
        self.name = name or self.path.name
        if member:
            with zipfile.ZipFile(self.path) as archive:
                self.size = archive.getinfo(member).file_size
        else:
            self.size = self.path.stat().st_size

    def read(self, offset, length):
        with self.path.open('rb') as source:
            source.seek(offset)
            return source.read(length)

    def open(self):
        return zipfile.ZipFile(self.path).open(self.member) if self.member else self.path.open('rb')


class Item:
    """Something that can be sent as a whole. names: how each file is called on the console."""

    def __init__(self, app, name, files, folder, names, n64=False, detail='', there=False):
        self.app, self.name, self.files, self.folder, self.names = app, name, files, folder, names
        self.n64, self.detail, self.there = n64, detail, there
        self.size = sum(file.size for file in files)


def local_files(store):
    found = []
    for system, path, _base, *info in {**game_files.scan(store), **game_files.scan_bios(store), **game_files.scan_switch(store)}.values():
        try:
            found.append(File(path, system, bios=info[0] if info else None))
        except OSError:
            continue
    return found


# --- games -----------------------------------------------------------------------------------------

def safe(name):
    return re.sub(r'^\.+', '_', re.sub(r'[\0-\x1f\\/:*?"<>|]', '_', name))[:200]


def _title(file):
    """Title id of a Switch file. The ticket inside names it; what cannot be read there comes from the file's name. None: not a Switch file."""
    named = re.search(r'\[(0[0-9a-f]{15})\]', file.name, re.I)
    named = named[1].upper() if named else ''
    if file.name.lower().endswith('.nsp'):
        head = file.read(0, 16)
        if head[:4] != b'PFS0':
            return None
        count, length = struct.unpack_from('<II', head, 4)
        if count > 4096 or length > 1024 * 1024:
            return None
        ticket = re.search(rb'([0-9a-f]{16})[0-9a-f]{16}\.tik', file.read(16 + count * 24, length), re.I)
        return ticket[1].decode().upper() if ticket else named
    return named if file.read(0x100, 4) == b'HEAD' else None


def _switch_games(files):
    """Each game with its newest update and its DLC. Ids of one game differ only in the last 13 bits: 0 is the game and 0x800 its update."""
    def version(file):
        found = re.search(r'\[v(\d+)\]', file.name, re.I)
        return int(found[1]) if found else 0
    bases, extras, result, used = [], {}, [], set()
    for file in files:
        try:
            title = _title(file)
        except (OSError, struct.error):
            continue
        if title is None:
            continue
        if not title or not int(title, 16) & 0x1fff:
            bases.append((file, title))
        elif title not in extras or version(file) > version(extras[title]):
            extras[title] = file
    for file, title in bases:
        stem = Path(file.name).stem
        plain = ' '.join(re.sub(r'\[[^\]]*\]|\((?:nsw2u|www\.)[^)]*\)', ' ', stem, flags=re.I).split()) or stem
        name, number = plain, 2
        while name.lower() in used:
            name, number = f'{plain} ({number})', number + 1
        used.add(name.lower())
        more = [(int(other, 16), extra) for other, extra in extras.items() if title and int(other, 16) & ~0x1fff == int(title, 16)]
        updates = sum(other & 0x1fff == 0x800 for other, _ in more)
        dlc = len(more) - updates
        detail = 'Con actualización y DLC' if updates and dlc else 'Con actualización' if updates else 'Con DLC' if dlc else ''
        result.append((name, [extra for _, extra in more] + [file], detail))
    return result


def games(system, files):
    """[(name, files, detail)] an emulator can play. An index counts only with every track it names."""
    own = [file for file in files if file.system == system]
    if system == 'switch':
        return _switch_games(own)
    result = []
    for file in own:
        extension, name = Path(file.name).suffix.lower(), Path(file.name).stem
        if system in game_files.CARTRIDGE:
            # A BIOS among the games is not a game.
            if not re.search(r'bios|^\._', file.name, re.I) and not (system == 'neogeo' and file.name.lower() == 'neogeo.zip'):
                result.append((name, [file], ''))
            continue
        if system in TRACKS and extension in ('.bin', '.iso', '.raw', '.wav', '.ogg'):
            continue
        try:
            if extension not in ('.cue', '.gdi'):
                if playable(file):
                    result.append((name, [file], ''))
                continue
            text = file.read(0, 65536).decode('utf-8', 'replace')
        except OSError:
            continue
        pattern = r'^\s*\d+\s+\d+\s+\d+\s+\d+\s+(?:"([^"\r\n]+)"|(\S+))\s+\d+\s*$' if extension == '.gdi' else r'^\s*FILE\s+(?:"([^"\r\n]+)"|(\S+))'
        named = list(dict.fromkeys((quoted or bare).lower() for quoted, bare in re.findall(pattern, text, re.I | re.M)))
        beside = {other.name.lower(): other for other in own if other.path.parent == file.path.parent}
        if named and all(track in beside for track in named):
            result.append((name, [beside[track] for track in named] + [file], ''))
    return result


# --- keys and firmware -------------------------------------------------------------------------------

def _key_kind(path):
    """prod.keys holds the console's keys and title.keys one per game. '' for any other file."""
    try:
        if path.stat().st_size > MAX_KEYS:
            return ''
        data = path.read_bytes()
    except OSError:
        return ''
    if not re.search(rb'^\s*\w+\s*=\s*[0-9a-f]{32,}\s*$', data, re.I | re.M):
        return ''
    if re.search(rb'^\s*(?:header_key|master_key_\w+)\s*=', data, re.I | re.M):
        return 'prod.keys'
    return 'title.keys' if re.search(rb'^\s*[0-9a-f]{32}\s*=', data, re.I | re.M) else ''


def picked_keys(path):
    """The key file the person chose, and the title.keys next to it."""
    path = Path(path)
    if _key_kind(path) != 'prod.keys':
        raise ValueError('Ese archivo no es prod.keys de una Switch.')
    beside = path.with_name('title.keys')
    return [File(path, 'switchkeys', 'prod.keys')] + ([File(beside, 'switchkeys', 'title.keys')] if _key_kind(beside) == 'title.keys' else [])


def picked_firmware(path):
    """The firmware inside a .zip, or the one next to the .nca file the person chose."""
    path = Path(path)
    files = []
    if path.suffix.lower() == '.zip':
        try:
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    parts = member.filename.split('/')
                    # Some emulators keep each one in a folder, as a file called 00.
                    name = parts[-2] if parts[-1] == '00' and len(parts) > 1 else parts[-1]
                    if game_files.NCA.fullmatch(name) and member.file_size:
                        files.append(File(path, 'switchfw', name, member=member.filename))
        except zipfile.BadZipFile:
            raise ValueError('El archivo .zip está dañado.') from None
    else:
        files = [File(other, 'switchfw') for other in sorted(path.parent.iterdir()) if game_files.NCA.fullmatch(other.name) and other.is_file()]
    if not any(file.name.lower().endswith('.cnmt.nca') for file in files) and len(files) < 100:
        raise ValueError('Ahí no hay un firmware completo de Switch. Elegir el .zip o uno de sus archivos .nca.')
    if len(files) > MAX_FIRMWARE_FILES or sum(file.size for file in files) > MAX_FIRMWARE:
        raise ValueError('El firmware es más grande de lo esperado.')
    return files


# --- what the console has ------------------------------------------------------------------------------

def _inside(app, folder):
    return folder if folder.startswith('/') else HOMEBREW + '/' + app + ('/' + folder if folder else '')


def _eden(console):
    """The folder ProsperoEden was told to use."""
    base = '/data/prosperoeden'
    try:
        chosen = json.loads(console.read(base + '/config/prosperoeden.json', 1024 * 1024).decode('utf-8-sig')).get('game_files')
        if isinstance(chosen, str) and re.fullmatch(r'/[^\0\r\n]+', chosen) and '..' not in chosen.split('/'):
            base = chosen.rstrip('/')
    except (ftplib.error_perm, ValueError, AttributeError):
        pass
    return base


def _name(console, app):
    try:
        data = json.loads(console.read(f'{HOMEBREW}/{app}/sce_sys/param.json', 1024 * 1024).decode('utf-8-sig'))['localizedParameters']
        return str(data[data['defaultLanguage']]['titleName']).strip()[:160] or app
    except (ftplib.error_perm, ValueError, KeyError, TypeError):
        return app


def search(target, files):
    """Compare what the console has with the files of this Deck.

    {'emulators': [{app, name, system, note, games: [Item], bios, blocked}], 'needs': [{kind, name, folder, item, ...}],
     'ports': [{name, needs, note, options: [Item], rejected}], 'suggested': [(name, repository, [(console, games)])]}"""
    result = {'emulators': [], 'needs': [], 'ports': [], 'suggested': []}
    playable_here = {}

    def matching(rule):
        if rule.system not in playable_here:
            playable_here[rule.system] = games(rule.system, files)
        return [game for game in playable_here[rule.system] if not rule.formats or rule.formats.search(game[1][-1].name)]

    with Console(target) as console:
        apps = [(entry.name, APP.fullmatch(entry.name)[1]) for entry in console.list(HOMEBREW) if entry.folder and APP.fullmatch(entry.name)]
        if not apps:
            raise ValueError('En la PS5 no hay homebrews instalados en /data/homebrew.')
        for app, code in apps:
            for rule in EMULATORS.get(code, []):
                name, folder = PROJECTS.get(code, PROJECTS['PPSA99016'])[0], _inside(app, rule.folder)
                row = {'app': app, 'name': name, 'system': rule.system, 'note': rule.note, 'games': [], 'blocked': ''}
                result['emulators'].append(row)
                if rule.eden:
                    base = _eden(console)
                    if not base.startswith('/data/'):
                        row['blocked'] = base
                        continue
                    folder = base + '/' + rule.folder
                    if not any(entry.name.lower() == 'prod.keys' for entry in console.list(base + '/keys')):
                        result['needs'].append(_need(app, name, 'switchkeys', base + '/keys', [file for file in files if file.system == 'switchkeys']))
                    if not any(entry.name.lower().endswith('.nca') for entry in console.list(base + '/firmware')):
                        result['needs'].append(_need(app, name, 'switchfw', base + '/firmware', [file for file in files if file.system == 'switchfw']))
                if rule.bios:
                    bios = _inside(app, rule.bios)
                    if not any(rule.bios_file.search(entry.name) if rule.bios_file else entry.size == BIOS_SIZE[rule.system] for entry in console.list(bios)):
                        chosen = choose_bios(rule.system, files)
                        need = _need(app, name, 'bios', bios, [file for file, _, _ in chosen], [called for _, called, _ in chosen])
                        need.update(system=rule.system, regions=[where for _, _, where in chosen if where])
                        result['needs'].append(need)
                there = {entry.name.lower() for entry in console.list(folder)}
                for game, parts, detail in matching(rule):
                    own = len(parts) > 1 if rule.own == 'tracks' else rule.own
                    called = safe(game if own else parts[0].name)
                    # A disc finds its tracks by name, so those keep theirs.
                    names = [part.name for part in parts] if own or len(parts) > 1 else [called]
                    row['games'].append(Item(app, game, parts, folder + '/' + called if own else folder, names, detail=detail, there=called.lower() in there))
                row['games'].sort(key=lambda item: item.name.casefold())
        originals = [file for file in files if file.system in PORT_SYSTEMS]
        for app, code in apps:
            port = PORTS.get(code)
            if not port or any(sum(bool(wanted.search(entry.name)) for entry in console.list(_inside(app, folder))) >= least for folder, wanted, least in port.has):
                continue
            row = {'app': app, 'name': _name(console, app), 'needs': port.needs, 'note': port.note, 'options': [], 'rejected': []}
            for file in originals:
                answer = check(port, file)
                if answer and answer[0] == 'no':
                    row['rejected'].append((file.name, answer[1]))
                elif answer:
                    n64 = port.system == 'n64'
                    row['options'].append(Item(app, file.name, [file], _inside(app, port.folder), [safe(Path(file.name).stem + '.z64' if n64 else file.name)], n64, answer[1]))
            result['ports'].append(row)
    covered = {row['system'] for row in result['emulators']}
    for code, (name, repository) in PROJECTS.items():
        missing = [(CONSOLES[rule.system], len(matching(rule))) for rule in EMULATORS[code] if rule.system not in covered]
        if any(count for _, count in missing):
            result['suggested'].append((name, repository, [(label, count) for label, count in missing if count]))
    return result


def _need(app, name, kind, folder, files, names=None):
    label = {'switchkeys': 'Claves de Switch', 'switchfw': 'Firmware de Switch'}.get(kind) or 'BIOS'
    item = Item(app, label, files, folder, names or [file.name for file in files]) if files else None
    return {'kind': kind, 'name': name, 'app': app, 'folder': folder, 'item': item}


# --- sending -------------------------------------------------------------------------------------------

class Refused(ValueError):
    """An answer about one game that leaves the connection as it was."""


def _put(console, item, stage, sent):
    """Send one game. It appears under its final name only when it is complete, and never replaces a file."""
    if item.folder.startswith(HOMEBREW + '/') and item.app not in {entry.name for entry in console.list(HOMEBREW)}:
        raise Refused('Esa aplicación ya no está en la PS5. Buscar otra vez.')
    there = {entry.name.lower() for entry in console.list(item.folder)}
    if any(name.lower() in there for name in item.names):
        raise Refused('Ya está en la PS5.')
    for file in item.files:
        if not file.member and file.path.suffix.lower() == '.zip' and file.read(0, 2) != b'PK':
            raise Refused('El archivo está dañado.')
    console.make_folders(stage)
    for file, name in zip(item.files, item.names):
        if item.n64:
            data = big_endian(file.read(0, file.size))
            if not data or len(data) != file.size:
                raise Refused('No se pudo leer el juego completo.')
            source = io.BytesIO(data)
        else:
            source = file.open()
        with source:
            console.write(stage + '/' + name, source, sent)
    arrived = {entry.name: entry.size for entry in console.list(stage)}
    if any(arrived.get(name) != file.size for file, name in zip(item.files, item.names)):
        raise ValueError('Llegó incompleto a la PS5. Probar otra vez.')
    console.make_folders(item.folder)
    for name in item.names:
        console.rename(stage + '/' + name, item.folder + '/' + name)


def _clear(target, stage):
    with Console(target, 60) as console:
        for entry in console.list(stage):
            if entry.folder is False:
                console.remove(stage + '/' + entry.name)
        try:
            console.remove_folder(stage)
        except ftplib.Error:
            pass  # it was never made


def _reason(error):
    if isinstance(error, FileNotFoundError):
        return 'El archivo ya no está en la Deck.'
    if isinstance(error, ftplib.Error):
        return 'La PS5 se quedó sin espacio.' if re.search(r'no space', str(error), re.I) else f'La PS5 respondió: {str(error)[:120]}'
    return str(error) if isinstance(error, ValueError) else 'Se cortó la conexión con la PS5.'


def send(target, items, progress=lambda text: None, cancel=None):
    """Send several things one after another. One that fails does not stop the others. {'sent', 'failed': [(item, reason)], 'cancelled', 'stopped'}"""
    stage = STAGE + '/' + secrets.token_hex(4)
    result = {'sent': [], 'failed': [], 'cancelled': False, 'stopped': ''}
    total, before, in_a_row = sum(item.size for item in items), 0, 0
    console = None
    dirty = False
    try:
        console = Console(target, 60)
        free = console.free()
        if free is not None and free < total:
            raise ValueError('No hay espacio suficiente en la PS5.')
        for index, item in enumerate(items):
            done = before

            def sent(length):
                nonlocal done
                ports.check_cancel(cancel)
                done += length
                progress(f'Copiando {item.name} ({index + 1} de {len(items)}): {done // 10 ** 6} de {total // 10 ** 6} MB')
            try:
                ports.check_cancel(cancel)
                console = console or Console(target, 60)
                dirty = True
                sent(0)
                _put(console, item, stage, sent)
                item.there = True
                result['sent'].append(item)
                in_a_row = 0
            except Refused as error:
                result['failed'].append((item, str(error)))
            except (ports.Cancelled, OSError, EOFError, ValueError, ftplib.Error, zipfile.BadZipFile) as error:
                result['cancelled'] = isinstance(error, ports.Cancelled)
                if not result['cancelled']:
                    result['failed'].append((item, _reason(error)))
                # A cut transfer leaves replies pending. Start again with a new connection and nothing half sent.
                if console:
                    console.ftp.close()
                console = None
                try:
                    _clear(target, stage)
                    dirty = False
                except (OSError, EOFError, ValueError, ftplib.Error) as problem:
                    result['stopped'] = _reason(problem)
                in_a_row += 1
                if _reason(error) == 'La PS5 se quedó sin espacio.':
                    result['stopped'] = _reason(error)
                elif in_a_row >= 5:
                    result['stopped'] = result['stopped'] or 'Fallaron varios envíos seguidos.'
                if result['cancelled'] or result['stopped']:
                    break
            before += item.size
    finally:
        if console:
            console.ftp.close()
        if dirty:
            try:
                _clear(target, stage)
            except (OSError, EOFError, ValueError, ftplib.Error):
                pass
    return result
