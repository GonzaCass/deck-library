"""What each PS5 emulator and port asks for in its own instructions, and how to tell which files they accept.

A match is decided by what the file holds (console, game code, region, hash), never by its name alone.
"""
import hashlib
import re
import struct
from pathlib import Path


def rx(text):
    return re.compile(text, re.I)


CONSOLES = {
    'switch': 'Switch', 'switch2': 'Switch 2', 'ps2': 'PlayStation 2', 'psx': 'PlayStation', 'psp': 'PSP', 'gamecube': 'GameCube', 'wii': 'Wii', 'wiiu': 'Wii U',
    'n64': 'Nintendo 64', 'snes': 'Super Nintendo', 'nes': 'NES', 'gba': 'Game Boy Advance', 'gbc': 'Game Boy Color', 'gb': 'Game Boy',
    'megadrive': 'Mega Drive', 'mastersystem': 'Master System', 'gamegear': 'Game Gear', 'segacd': 'Mega-CD', 'dreamcast': 'Dreamcast',
    'pcengine': 'PC Engine', 'pcenginecd': 'PC Engine CD', 'neogeo': 'Neo Geo', 'xbox': 'Xbox', 'xbox360': 'Xbox 360', 'mame': 'Arcade',
}
# Consoles whose discs may come as an index and its tracks.
TRACKS = {'psx', 'segacd', 'pcenginecd', 'dreamcast'}
NO_7Z = rx(r'\.(?!7z$)\w+$')
SEGACD_BIOS, PCECD_BIOS, NEOGEO_BIOS = rx(r'^bios_cd_[uej]\.bin$'), rx(r'^syscard3\.pce$'), rx(r'^neogeo\.zip$')
SETS = 'Los juegos tienen que ser de una colección para FinalBurn Neo.'


class Emulator:
    """One console of one emulator. folder: where its games go, inside the app unless it starts with "/".
    own: a folder for each game, always (True) or only for discs with tracks ('tracks')."""

    def __init__(self, system, folder, own=False, bios='', bios_file=None, formats=None, note='', eden=False):
        self.system, self.folder, self.own, self.bios, self.bios_file = system, folder, own, bios, bios_file
        self.formats, self.note, self.eden = formats, note, eden


EDEN = [Emulator('switch', 'roms', own=True, eden=True)]  # one folder per game, with its update and DLC
EMULATORS = {
    'PPSA99203': [Emulator('ps2', '/data/PCSX2/games', bios='/data/PCSX2/bios')],
    'PPSA98510': [Emulator('psx', '/data/SwanStationPS5/games', own=True, bios='/data/SwanStationPS5/bios')],
    'PPSA99016': EDEN, 'PPSA99008': EDEN,
    'PPSA99021': [Emulator('switch2', '/data/mariachii/roms')],
    'PPSA99764': [Emulator('gamecube', '/data/porpoise/games'), Emulator('wii', '/data/porpoise/games')],
    'PPSA99403': [Emulator('psp', '/data/PS5SXP/games')],
    'PPSA99131': [Emulator('psp', 'memstick/PSP/GAME', formats=rx(r'\.(?:iso|cso|chd)$'))],
    'PPSA99064': [Emulator('n64', '/data/mupen64plus/roms', formats=NO_7Z)],
    'PPSA99922': [Emulator('snes', '/data/snes9x/roms')],
    'PPSA99013': [Emulator('nes', '/data/fceumm/roms/NES')],
    'PPSA99209': [Emulator('gba', '/data/PS5GBA/games', formats=NO_7Z)],
    'PPSA99210': [Emulator('gb', '/data/PS5GBC/games', formats=NO_7Z), Emulator('gbc', '/data/PS5GBC/games', formats=NO_7Z)],
    'PPSA99921': [Emulator('megadrive', '/data/genplus/roms/MegaDrive'), Emulator('mastersystem', '/data/genplus/roms/MasterSystem'),
                  Emulator('gamegear', '/data/genplus/roms/GameGear'),
                  Emulator('segacd', '/data/genplus/roms/SegaCD', own='tracks', bios='/data/genplus/bios', bios_file=SEGACD_BIOS)],
    'PPSA99247': [Emulator('dreamcast', 'games', own='tracks')],
    'PPSA99925': [Emulator('pcengine', '/data/pce/roms/PCEngine'),
                  Emulator('pcenginecd', '/data/pce/roms/PCEngineCD', own='tracks', formats=rx(r'\.(?:cue|chd)$'), bios='/data/pce/bios', bios_file=PCECD_BIOS)],
    'PPSA99924': [Emulator('neogeo', '/data/fbneo/roms', bios='/data/fbneo/roms', bios_file=NEOGEO_BIOS, note=SETS)],
}
# Name and project of each one, also to suggest it when a console has games here and no emulator there.
PROJECTS = {
    'PPSA98510': ('SwanStationPS5', 'darkxex/SwanStationPS5'), 'PPSA99203': ('PS5SX2', 'Swordpdf/PS5SX2'), 'PPSA99016': ('ProsperoEden', 'heydemoura/ProsperoEden'),
    'PPSA99021': ('Mariachii', 'mihawk-99/PS5_Mariachii'), 'PPSA99764': ('Porpoise', 'elripalda/Porpoise'), 'PPSA99403': ('PS5SXP', 'Swordpdf/PS5SXP'),
    'PPSA99064': ('Mupen64Plus PS5', 'TheRealRetro/mupen64plus-ps5'), 'PPSA99922': ('Snes9x PS5', 'MisterTemaki/snes9xPS5'), 'PPSA99013': ('FCEUmm PS5', 'MisterTemaki/fceummPS5'),
    'PPSA99209': ('PS5GBAX', 'Yahballon/PS5GBAX'), 'PPSA99210': ('GBCXY', 'Yahballon/PS5GBCX'), 'PPSA99921': ('Genesis Plus GX PS5', 'MisterTemaki/genplusgxPS5'),
    'PPSA99247': ('PSFlyCast', 'Press5elect/PSFlycast'), 'PPSA99925': ('Beetle PCE PS5', 'MisterTemaki/beetlepcePS5'), 'PPSA99924': ('FBNeo PS5', 'MisterTemaki/FBNeo-PS5'),
}

DISC, N64_GAME, XISO = rx(r'\.(?:iso|gcm|ciso)$'), rx(r'\.(?:z64|n64|v64)$'), rx(r'\.iso$')


class Port:
    """A port that plays one game. has: (folder, files, how many) that mean it already has it."""

    def __init__(self, needs, system, codes=(), title='', has=(), folder='', formats=None, revision=None, sha1=(), untested=(), names=(), modified='', other='', note=''):
        self.needs, self.system, self.codes, self.title, self.has, self.folder = needs, system, codes, rx(title), has, folder
        self.formats, self.revision, self.sha1, self.untested, self.names = formats, revision, sha1, untested, names
        self.modified, self.other, self.note = modified, other, note


def in_app(text):
    return [('', rx(text), 1)]


PORTS = {
    'PPSA99310': Port('Super Mario 64 de Nintendo 64 (USA o Japón)', 'n64', ('NSME', 'NSMJ'), r'^super mario 64', in_app(r'^sm64\.o2r$|\.z64$'),
                      sha1=('9bef1128717f958171a4afac3ed78ee2bb4e86ce', '8a20a5c83d6ceb0f0506cfc9fa20d8f438cafe51')),
    'PPSA64064': Port('Donkey Kong 64 de Nintendo 64 (USA)', 'n64', ('NDOE',), r'donkey kong 64', [('', N64_GAME, 1)], sha1=('cf806ff2603640a748fca5026ded28802f1f4a50',)),
    'PPSA64065': Port("Conker's Bad Fur Day de Nintendo 64 (USA)", 'n64', ('NFUE',), r'conker', [('', N64_GAME, 1)], sha1=('4cbadd3c4e0729dec46af64ad018050eada4f47a',),
                      modified='Está modificada. El port acepta cambios de textos o imágenes, pero no de código.'),
    'PPSA99264': Port('Smash Remix 2.0.1, hecho a partir de Super Smash Bros. de Nintendo 64 (USA)', 'n64', ('NALE',), r'smash (?:bros|remix)', in_app(r'\.z64$|^battleship.*\.o2r$'),
                      sha1=('13716381ed5e29be2606e0f4724b18fd00789d04',), other='Es el juego original o una modificación distinta. Hay que aplicarle el parche de Smash Remix 2.0.1.'),
    'PPSA99309': Port('The Wind Waker de GameCube (USA)', 'gamecube', ('GZLE01',), r'wind waker', [('', DISC, 1)], revision=0),
    'PPSA99312': Port('Super Mario Sunshine de GameCube (USA)', 'gamecube', ('GMSE01',), r'mario sunshine', [('', DISC, 1)], revision=0),
    'PPSA99305': Port('Twilight Princess de GameCube (USA)', 'gamecube', ('GZ2E01',), r'twilight princess', in_app(r'\.(?:iso|ciso)$'), untested=('GZ2P01', 'GZ2J01'), formats=rx(r'\.(?:iso|ciso)$')),
    'PPSA42069': Port('Metal Gear Solid: The Twin Snakes de GameCube (USA), los dos discos', 'gamecube', ('GGSEA4',), r'twin snakes', [('twin-snakes', rx(r'\.(?:iso|gcm)$'), 2)],
                      folder='twin-snakes', formats=rx(r'\.(?:iso|gcm)$')),
    'PPSA96402': Port('Super Mario Galaxy 2 de Wii (USA), en .rvz', 'wii', ('SB4E01',), r'mario galaxy 2', [('/data/faceship', rx(r'\.rvz$'), 1), ('/data/faceship/nand', rx('.'), 1)],
                      folder='/data/faceship', formats=rx(r'\.rvz$')),
    'PPSA99063': Port('The Return of the King de Xbox (USA)', 'xbox', ('4541003E',), r'return of the king', [('/data/rotk', rx(r'\.iso$|^game$'), 1)], folder='/data/rotk'),
    'PPSA92008': Port('SmackDown vs. Raw 2008 de Xbox 360', 'xbox360', ('5451080B',), r'smackdown.*2008', [('', XISO, 1), ('Assets', rx(r'^default\.xex$'), 1)]),
    'PPSA95290': Port('Mortal Kombat Komplete Edition de Xbox 360', 'xbox360', ('575207FD',), r'mortal kombat.*(?:komplete|\b9\b)', [('', XISO, 1), ('assets', rx(r'^default\.xex$'), 1)]),
    'PPSA48080': Port('Metal Gear Rising de Xbox 360, más su Title Update 4', 'xbox360', ('4B4E080A',), r'metal gear rising', [('install', XISO, 1), ('', rx(r'^(?:UserData|game)$'), 1)],
                      folder='install', note='También necesita el Title Update 4, que se copia aparte.'),
    'PPSA98638': Port('Daytona USA de arcade: daytona.zip y daytona93.zip', 'mame', title=r'^daytona', has=[('roms', rx(r'^daytona93\.zip$'), 1)], folder='roms',
                      names=('daytona.zip', 'daytona93.zip')),
}
PORT_SYSTEMS = {port.system for port in PORTS.values()}

BIOS_SIZE = {'psx': 512 * 1024, 'ps2': 4 * 1024 * 1024}
# SwanStation finds a BIOS by these names. The hashes tell which file deserves each one, whatever it is called here.
PS1_BIOS = [
    ('SCPH1001.BIN', 'USA', ('924e392ed05558ffdb115408c263dccf', 'da27e8b6dab242d8f91a9b25d80c63b8', 'dc2b9bf8da62ec93e868cfd29f0d067d')),
    ('scph5501.bin', 'USA', ('490f666e1afb15b7362b406ed1cea246',)),
    ('scph5502.bin', 'Europa', ('32736f17079d0b2b7024407c39bd3050',)),
    ('scph5500.bin', 'Japón', ('8dd7d5296a650fac7319bce665a6a53c',)),
]
REGION = {'E': 'USA', 'P': 'Europa', 'J': 'Japón', 'D': 'Alemania', 'F': 'Francia', 'S': 'España', 'I': 'Italia', 'K': 'Corea'}


def region(code):
    return REGION.get(code[3:4], 'Otra región')


def choose_bios(system, files):
    """One BIOS per region out of all the ones at hand: [(file, name on the console, region)]."""
    own = [file for file in files if file.bios and file.bios['console'] == system]
    chosen = []
    if system == 'psx':
        for name, where, hashes in PS1_BIOS:
            file = next((other for md5 in hashes for other in own if other.bios['md5'] == md5), None)
            if file:
                chosen.append((file, name, where))
    elif system == 'segacd':
        for letter, where in (('U', 'USA'), ('E', 'Europa'), ('J', 'Japón')):
            name = f'bios_CD_{letter}.bin'
            same = sorted((other for other in own if other.bios['region'] == letter), key=lambda other: other.name.lower() != name.lower())
            if same:
                chosen.append((same[0], name, where))
    elif system == 'ps2':
        def rank(file):
            # 2.00 first; the 2.50 of the television comes last.
            version = int(file.bios['version'][:4])
            return 10 ** 6 if version == 200 else 0 if version > 230 else version * 100 + int(file.bios['version'][6:8])
        for letter, where in (('A', 'USA'), ('E', 'Europa'), ('J', 'Japón')):
            retail = [other for other in own if other.bios['version'][4:6] == letter + 'C']  # only retail consoles
            if retail:
                file = max(retail, key=rank)
                if file.name.lower() not in [name.lower() for _, name, _ in chosen]:
                    chosen.append((file, file.name, where))
    elif own:
        chosen.append((own[0], 'neogeo.zip' if system == 'neogeo' else 'syscard3.pce', ''))
    return chosen


N64_ORDER = {'80371240': (0, 1, 2, 3), '37804012': (1, 0, 3, 2), '40123780': (3, 2, 1, 0)}


def big_endian(data):
    """The three ways to store a Nintendo 64 game hold the same bytes in another order. Ports expect the first."""
    order = N64_ORDER.get(data[:4].hex())
    if not order or len(data) % 4:
        return None
    result = bytearray(len(data))
    for place, source in enumerate(order):
        result[place::4] = data[source::4]
    return bytes(result)


def _nintendo(header):
    if len(header) < 0x20:
        return None
    wii = header[0x18:0x1c] == bytes.fromhex('5d1c9ea3')
    if not wii and header[0x1c:0x20] != bytes.fromhex('c2339f3d'):
        return None
    return {'system': 'wii' if wii else 'gamecube', 'code': header[:6].decode('latin-1'), 'disc': header[6], 'revision': header[7]}


def _xbox(file):
    """Title id of an Xbox or Xbox 360 disc, from the program it starts."""
    for base in (0, 0x18300000, 0xfd90000, 0x2080000):
        volume = file.read(base + 32 * 2048, 28)
        if volume[:20] != b'MICROSOFT*XBOX*MEDIA':
            continue
        root, size = struct.unpack_from('<II', volume, 20)
        table, pending, seen = file.read(base + root * 2048, min(size, 1024 * 1024)), [0], set()
        while pending:
            at = pending.pop()
            if at in seen or at + 14 > len(table):
                continue
            seen.add(at)
            left, right, start, length = struct.unpack_from('<HHII', table, at)
            pending += [branch * 4 for branch in (left, right) if branch not in (0, 0xffff)]
            name = table[at + 14:at + 14 + table[at + 13]].lower()
            if name not in (b'default.xex', b'default.xbe'):
                continue
            program = file.read(base + start * 2048, min(length, 16384))
            if name == b'default.xbe':
                certificate = struct.unpack_from('<I', program, 0x118)[0] - struct.unpack_from('<I', program, 0x104)[0]
                return {'system': 'xbox', 'code': f'{struct.unpack_from("<I", program, certificate + 8)[0]:08X}'}
            for index in range(min(struct.unpack_from('>I', program, 0x14)[0], 256)):
                key, value = struct.unpack_from('>II', program, 0x18 + index * 8)
                if key == 0x40006:
                    return {'system': 'xbox360', 'code': f'{struct.unpack_from(">I", program, value + 12)[0]:08X}'}
    return None


def identify(file):
    """Console and game code written inside a file. None when it cannot be told."""
    try:
        head, extension = file.read(0, 128), Path(file.name).suffix.lower()
        if file.system == 'n64':
            data = big_endian(head)
            return data and {'system': 'n64', 'code': data[0x3b:0x3f].decode('latin-1')}
        if file.system in ('gamecube', 'wii'):
            if head[:4] in (b'RVZ\1', b'WIA\1'):
                return _nintendo(head[0x58:])
            if extension == '.ciso':
                return _nintendo(file.read(0x8000, 32)) if head[:4] == b'CISO' and head[8] == 1 else None
            if extension == '.wbfs':
                return _nintendo(file.read(0x200, 32)) if head[:4] == b'WBFS' else None
            return _nintendo(head)
        if file.system in ('xbox', 'xbox360'):
            return _xbox(file)
    except (OSError, struct.error, IndexError):
        pass
    return None


def playable(file):
    """Whether a disc image is what its extension says."""
    if file.system in ('gamecube', 'wii'):
        return identify(file) is not None
    head, extension = file.read(0, 32), Path(file.name).suffix.lower()
    marks = {'.chd': b'MComprHD', '.pbp': b'\0PBP', '.cso': b'CISO', '.zso': b'ZISO', '.nup': b'NUP\1'}
    if extension in marks:
        return head.startswith(marks[extension])
    if extension == '.nro':
        return head[0x10:0x14] == b'NRO0'
    if extension == '.cdi':
        return file.size > 1024 * 1024  # its only mark is at the end
    return extension == '.iso' and file.read(0x8001, 5) == b'CD001'


def check(port, file):
    """('yes' | 'maybe' | 'no', reason), or None when the file has nothing to do with this port."""
    if port.names:
        return ('yes', '') if file.system == port.system and file.name.lower() in port.names else None
    named = bool(port.title.search(file.name))
    if file.system != port.system:
        return ('no', f'Es de {CONSOLES[file.system]}.') if named else None
    info = identify(file)
    if not info:
        return ('no', 'No se pudo reconocer el archivo.') if named else None
    code, untested = info['code'], info['code'] in port.untested
    if code not in port.codes and not untested:
        if not port.system.startswith('xbox') and any(wanted[:3] == code[:3] for wanted in port.codes):
            return 'no', f'Es la versión de {region(code)}.'
        return ('no', 'Es otro juego u otra edición.') if named else None
    formats = port.formats or (DISC if port.system == 'gamecube' else None)
    if formats and not formats.search(file.name):
        return 'no', f'Está en {Path(file.name).suffix.lower()}. Convertirlo con Dolphin.'
    if port.revision is not None and info['revision'] != port.revision:
        return 'no', 'Es otra revisión del disco.'
    if port.sha1:
        data = big_endian(file.read(0, file.size)) if file.size <= 64 * 1024 * 1024 else None
        if hashlib.sha1(data or b'', usedforsecurity=False).hexdigest() not in port.sha1:
            return ('maybe', port.modified) if data and port.modified else ('no', port.other or 'Está modificada o es otra revisión.')
    if untested:
        return 'maybe', f'Es la versión de {region(code)}. El port se probó con la de USA.'
    return 'yes', f'Disco {info["disc"] + 1}.' if port.codes[0] == 'GGSEA4' else ''
