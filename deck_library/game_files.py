"""Original games and console BIOS files the linked PC may read, so it can pass them to another console. Nothing here changes a file."""
import base64
import hashlib
import re
from pathlib import Path

# Folder name used by the PC -> folder names used here, and the files each console plays.
ARCHIVE = ('.zip', '.7z')
SYSTEMS = {
    'n64': (('n64',), ('.z64', '.n64', '.v64', *ARCHIVE)),
    'gamecube': (('gc', 'gamecube'), ('.iso', '.gcm', '.ciso', '.rvz')),
    'wii': (('wii',), ('.iso', '.rvz', '.wbfs')),
    'wiiu': (('wiiu',), ('.wux', '.wud')),
    'ps2': (('ps2',), ('.iso', '.chd', '.cso', '.zso')),
    'psx': (('psx', 'ps1'), ('.cue', '.bin', '.chd', '.pbp')),
    'xbox': (('xbox',), ('.iso',)),
    'xbox360': (('xbox360',), ('.iso',)),
    'gb': (('gb',), ('.gb', *ARCHIVE)),
    'gbc': (('gbc',), ('.gbc', '.gb', *ARCHIVE)),
    'gba': (('gba',), ('.gba', *ARCHIVE)),
    'nes': (('nes', 'famicom'), ('.nes', '.unf', '.unif', *ARCHIVE)),
    'snes': (('snes', 'sfc', 'snesna'), ('.sfc', '.smc', '.swc', '.fig', *ARCHIVE)),
    'megadrive': (('megadrive', 'genesis', 'megadrivejp'), ('.md', '.gen', '.smd', '.bin', *ARCHIVE)),
    'mastersystem': (('mastersystem',), ('.sms', *ARCHIVE)),
    'gamegear': (('gamegear',), ('.gg', *ARCHIVE)),
    'pcengine': (('pcengine', 'tg16'), ('.pce', *ARCHIVE)),
    'neogeo': (('neogeo',), ('.zip',)),
    'pcenginecd': (('pcenginecd', 'tg-cd'), ('.cue', '.chd', '.bin', '.iso', '.wav', '.ogg')),
    'segacd': (('segacd', 'megacd'), ('.cue', '.chd', '.bin', '.iso', '.wav', '.ogg')),
    'dreamcast': (('dreamcast',), ('.gdi', '.cue', '.chd', '.cdi', '.bin', '.raw')),
    'psp': (('psp',), ('.iso', '.cso', '.chd', '.pbp')),
    'switch': (('switch',), ('.nsp', '.xci')),
    'switch2': (('switch2',), ('.nup', '.nro')),
    'mame': (('mame', 'arcade', 'model2'), ('.zip',)),
}
# The PC takes these as they are, so their first bytes are not read: there can be thousands.
CARTRIDGE = {'gb', 'gbc', 'gba', 'nes', 'snes', 'megadrive', 'mastersystem', 'gamegear', 'pcengine', 'neogeo', 'mame'}
MAX_FILES = 15000
PS1_BIOS, PS2_BIOS = 512 * 1024, 4 * 1024 * 1024
SEGACD_BIOS, PCENGINE_BIOS, NEOGEO_MAX = 128 * 1024, 256 * 1024, 32 * 1024 * 1024
HEAD = 128
BLOCK = 1024 * 1024


def roots(store):
    from .discovery import emudeck_paths
    from .installations import settings
    found = [Path(emudeck_paths(Path.home())['roms']), *map(Path, settings(store).get('rom_roots', []))]
    return list(dict.fromkeys(root.resolve() for root in found if root.is_dir()))


def scan(store, folders=None):
    """Every file by its public id. The id says nothing about where the file is."""
    found = {}
    for root in roots(store) if folders is None else [Path(folder).resolve() for folder in folders]:
        for system, (names, extensions) in SYSTEMS.items():
            for name in names:
                base = root / name
                if not base.is_dir():
                    continue
                for path in sorted(base.rglob('*')):
                    if path.suffix.lower() not in extensions or not path.is_file():
                        continue
                    # A link may not lead outside the library.
                    if not path.resolve().is_relative_to(base.resolve()):
                        continue
                    found[hashlib.sha256(str(path).encode()).hexdigest()[:20]] = (system, path, base)
                    if len(found) >= MAX_FILES:
                        return found
    return found


def bios_info(path):
    """Console and version, region or hash of a BIOS, or None for any other file."""
    size = path.stat().st_size
    if path.name.lower() == 'neogeo.zip':
        if size > NEOGEO_MAX:
            return None
        data = path.read_bytes()
        return {'console': 'neogeo'} if data[:2] == b'PK' and b'000-lo.lo' in data else None
    if size == SEGACD_BIOS:
        with path.open('rb') as source:
            data = source.read(512)
        region = chr(data[0x1f0])
        if data[0x100:0x104] != b'SEGA' or b'BOOT ROM' not in data[0x120:0x160] or region not in 'UEJ':
            return None
        return {'console': 'segacd', 'region': region}
    if size == PCENGINE_BIOS:
        known = hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest() == '38179df8f4ac870017db21ebcbf53114'
        return {'console': 'pcenginecd'} if known else None
    if size not in (PS1_BIOS, PS2_BIOS):
        return None
    with path.open('rb') as source:
        data = source.read(512)
        if size == PS1_BIOS:
            if b'Sony Computer Entertainment' not in data:
                return None
            return {'console': 'psx', 'md5': hashlib.md5(data + source.read(), usedforsecurity=False).hexdigest()}
        data += source.read(256 * 1024 - 512)
    # The first files of a PlayStation 2 BIOS are listed one after another, 16 bytes each.
    entry, offset = data.find(b'RESET\0\0\0\0\0'), 0
    while 0 <= entry <= len(data) - 16 and data[entry]:
        if data[entry:entry + 7] == b'ROMVER\0':
            version = data[offset:offset + 14]
            return {'console': 'ps2', 'version': version.decode('ascii')} if re.fullmatch(rb'\d{4}[A-Z]{2}\d{8}', version) else None
        offset += int.from_bytes(data[entry + 12:entry + 16], 'little') + 15 & ~15
        entry += 16
    return None


def scan_bios(store, folders=None):
    """BIOS files the PC may ask for. Each one is listed once."""
    found, seen = {}, set()
    if folders is None:
        from .discovery import emudeck_paths
        folders = [emudeck_paths(Path.home())['bios'], *(folder for root in roots(store) for folder in (root.parent / 'bios', root / 'neogeo'))]
    for base in dict.fromkeys(Path(folder).resolve() for folder in folders):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob('*')):
            try:
                if not path.is_file() or not path.resolve().is_relative_to(base.resolve()):
                    continue
                info = bios_info(path)
            except OSError:
                continue
            content = info and tuple(info.values())
            if not info or content in seen:
                continue
            seen.add(content)
            found[hashlib.sha256(str(path).encode()).hexdigest()[:20]] = ('bios', path, base, info)
    return found


NCA = re.compile(r'[0-9a-f]{32}(?:\.cnmt)?\.nca', re.I)


def key_generation(path):
    """Newest generation a key file opens, or -1. The values are not kept."""
    if path.stat().st_size > 1024 * 1024:
        return -1
    found = re.findall(rb'^\s*master_key_([0-9a-f]{2})\s*=', path.read_bytes(), re.I | re.M)
    return max((int(value, 16) for value in found), default=-1)


def scan_switch(store, folders=None):
    """The person's own Switch keys and firmware. The PC reads them only when the person asks it to."""
    home = Path.home()
    if folders is None:
        from .discovery import emudeck_paths
        bios = Path(emudeck_paths(home)['bios'])
        data = home / '.local/share'
        names = ('eden', 'citron', 'yuzu')
        keys = [*(bios / name / 'keys' for name in names), *(data / name / 'keys' for name in names), bios / 'ryujinx/keys', home / '.config/Ryujinx/system']
        firmware = [*(bios / name / 'firmware' for name in names), *(data / name / 'nand/system/Contents/registered' for name in names)]
    else:
        keys = firmware = [Path(folder) for folder in folders]
    chosen = []
    prod = [(key_generation(folder / 'prod.keys'), folder / 'prod.keys') for folder in keys if (folder / 'prod.keys').is_file()]
    if prod and max(prod, key=lambda item: item[0])[0] >= 0:
        # Newer keys also open what the older ones do.
        chosen.append(('switchkeys', max(prod, key=lambda item: item[0])[1]))
        chosen += [('switchkeys', folder / 'title.keys') for folder in keys if (folder / 'title.keys').is_file()][:1]
    for folder in firmware:
        files = [path for path in sorted(folder.iterdir()) if NCA.fullmatch(path.name) and path.is_file()] if folder.is_dir() else []
        if any(path.name.lower().endswith('.cnmt.nca') for path in files):
            chosen += [('switchfw', path) for path in files[:2000]]
            break
    return {hashlib.sha256(str(path).encode()).hexdigest()[:20]: (system, path, path.parent) for system, path in chosen}


def catalogue(files):
    rows = []
    for identity, (system, path, base, *info) in files.items():
        try:
            size = path.stat().st_size
            head = b''
            if system not in CARTRIDGE and system not in ('bios', 'switchkeys', 'switchfw'):
                with path.open('rb') as source:
                    head = source.read(HEAD)
        except OSError:
            continue
        extra = {'bios': info[0]} if info else {}
        rows.append({**extra, 'id': identity, 'system': system, 'folder': path.parent.relative_to(base).as_posix(),
                     'name': path.name, 'size': size, 'head': base64.b64encode(head).decode()})
    return {'files': rows}


def part(files, data):
    """The path and the exact range the PC asked for."""
    entry = files.get(data.get('id')) if isinstance(data.get('id'), str) else None
    offset, length = data.get('offset'), data.get('length')
    if entry is None or type(offset) is not int or type(length) is not int:
        raise ValueError('Ese juego ya no está en la Steam Deck.')
    size = entry[1].stat().st_size
    if offset < 0 or length <= 0 or offset + length > size:
        raise ValueError('El juego cambió en la Steam Deck. Buscar otra vez.')
    return entry[1], offset, length


def copy(path, offset, length, output):
    with path.open('rb') as source:
        source.seek(offset)
        while length:
            block = source.read(min(BLOCK, length))
            if not block:
                raise ConnectionError('El archivo se acortó durante la lectura.')
            output.write(block)
            length -= len(block)
