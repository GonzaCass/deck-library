"""Unified EmuDeck / ES-DE auto-detection, storage space guard, OS-aware filtering, and mirror sync engine."""
from __future__ import annotations

import getpass
import json
import os
import pathlib
import re
import shutil
import stat
import tempfile
import time
from zipfile import BadZipFile, ZipFile

from . import layout
from .installations import emudeck_paths, flatpak_apps, settings as load_settings
from .models import atomic_json

# Minimum free safety buffer kept on any destination volume so sync never fills the disk.
MIN_RESERVE_BYTES = 1 * 1024**3          # 1 GiB minimum
MAX_RESERVE_BYTES = 2 * 1024**3          # 2 GiB cap
MAX_BUNDLE_BYTES = 16 * 1024**3          # 16 GiB per single streamed bundle
MAX_BUNDLE_ENTRIES = 25000

# Windows-only executable/binary extensions NEVER allowed when syncing into Linux/SteamOS.
WINDOWS_ONLY_EXTS = {
    '.exe', '.dll', '.bat', '.cmd', '.msi', '.msp', '.ps1', '.psm1',
    '.lnk', '.vbs', '.vbe', '.wsf', '.com', '.sys', '.scr', '.ocx',
    '.cab', '.reg', '.pdb', '.lib', '.exp', '.cpl', '.drv',
}

# Portable extensions allowed when syncing the `emuladores` category (configs/profiles/cheats only).
EMULATOR_CONFIG_EXTS = {
    '.ini', '.cfg', '.conf', '.json', '.toml', '.yaml', '.yml', '.xml',
    '.txt', '.md', '.cht', '.pnach', '.glsl', '.slang', '.glslp', '.slangp',
    '.pal', '.opt', '.rmp', '.lpl', '.srm', '.sav', '.mcr', '.mcd', '.gci',
    '.ps2', '.mem', '.dsv', '.png', '.jpg', '.webp', '.svg',
}

# Canonical mirror categories shared between Deckstop (TodoJuegos) and Deck Library.
MIRROR_CATEGORIES = (
    {
        'id': 'sync',
        'label': 'Carpeta Sync',
        'description': 'Carpeta espejo dedicada (sync/) lista para compartir cualquier archivo entre PC y Steam Deck.',
        'default_enabled': True,
        'os_policy': 'filter_win_bins',
        'emudeck_key': None,
        'esde_sub': None,
        'decklib_sub': 'sync',
    },
    {
        'id': 'partidas',
        'label': 'Partidas guardadas (Saves)',
        'description': 'Guardados de emuladores y juegos. Reutiliza ~/Emulation/saves cuando EmuDeck está instalado.',
        'default_enabled': True,
        'os_policy': 'filter_win_bins',
        'emudeck_key': 'saves',
        'esde_sub': None,
        'decklib_sub': 'partidas',
    },
    {
        'id': 'bios',
        'label': 'BIOS locales',
        'description': 'Volcados propios de BIOS, verificados. Van directo a ~/Emulation/bios si EmuDeck está instalado.',
        'default_enabled': True,
        'os_policy': 'filter_win_bins',
        'emudeck_key': 'bios',
        'esde_sub': None,
        'decklib_sub': 'bios',
    },
    {
        'id': 'roms',
        'label': 'Juegos / ROMs',
        'description': 'ROMs e ISOs organizadas por consola. Reutiliza ~/Emulation/roms cuando EmuDeck está activo.',
        'default_enabled': False,
        'os_policy': 'filter_win_bins',
        'emudeck_key': 'roms',
        'esde_sub': None,
        'decklib_sub': 'roms',
    },
    {
        'id': 'ports',
        'label': 'Ports compatibles (Linux)',
        'description': 'Solo ports nativos Linux/AppImage y datos portables; excluye automáticamente ejecutables .exe/.dll de Windows.',
        'default_enabled': False,
        'os_policy': 'linux_ports_only',
        'emudeck_key': None,
        'esde_sub': None,
        'decklib_sub': 'ports',
    },
    {
        'id': 'configuraciones',
        'label': 'Configuraciones y perfiles',
        'description': 'Ajustes portables de controles, perfiles y configuraciones de emuladores compatibles.',
        'default_enabled': True,
        'os_policy': 'filter_win_bins',
        'emudeck_key': None,
        'esde_sub': None,
        'decklib_sub': 'configuraciones',
    },
    {
        'id': 'emuladores',
        'label': 'Emuladores (solo configs · respeta SO)',
        'description': 'Respeta el sistema operativo: nunca copia .exe/.dll a SteamOS. Solo sincroniza configs, shaders y mapeos portables.',
        'default_enabled': False,
        'os_policy': 'emulator_configs_only',
        'emudeck_key': None,
        'esde_sub': None,
        'decklib_sub': 'configuraciones/emuladores',
    },
    {
        'id': 'texturas',
        'label': 'Texturas HD y Mods',
        'description': 'Packs de texturas y mods portables. Reutiliza ~/Emulation/texturepacks cuando EmuDeck está instalado.',
        'default_enabled': False,
        'os_policy': 'filter_win_bins',
        'emudeck_key': 'texturepacks',
        'esde_sub': None,
        'decklib_sub': 'texturas',
    },
    {
        'id': 'themes',
        'label': 'Temas y ES-DE',
        'description': 'Temas, gamelists y colecciones de EmulationStation Desktop Edition (~/ES-DE/themes).',
        'default_enabled': False,
        'os_policy': 'filter_win_bins',
        'emudeck_key': None,
        'esde_sub': 'themes',
        'decklib_sub': 'themes',
    },
)

CATEGORY_BY_ID = {c['id']: c for c in MIRROR_CATEGORIES}

# Cross-platform emulator catalogue so Deckstop & Deck Library show native Linux equivalents instead of copying .exe files.
KNOWN_EMULATORS = (
    ('retroarch', 'RetroArch', 'Multi-sistema', 'org.libretro.RetroArch', ('retroarch',)),
    ('dolphin-emu', 'Dolphin', 'Wii / GameCube', 'org.DolphinEmu.dolphin-emu', ('dolphin-emu', 'dolphin')),
    ('pcsx2-qt', 'PCSX2', 'PlayStation 2', 'net.pcsx2.PCSX2', ('pcsx2-qt', 'pcsx2')),
    ('duckstation', 'DuckStation', 'PlayStation', 'org.duckstation.DuckStation', ('duckstation', 'duckstation-qt')),
    ('ppsspp', 'PPSSPP', 'PSP', 'org.ppsspp.PPSSPP', ('ppsspp', 'PPSSPPSDL')),
    ('cemu', 'Cemu', 'Wii U', 'info.cemu.Cemu', ('cemu', 'Cemu')),
    ('rpcs3', 'RPCS3', 'PlayStation 3', 'net.rpcs3.RPCS3', ('rpcs3',)),
    ('mgba', 'mGBA', 'Game Boy / GBA', 'io.mgba.mGBA', ('mgba', 'mgba-qt')),
    ('azahar', 'Azahar', 'Nintendo 3DS', 'org.azahar_emu.Azahar', ('azahar',)),
    ('melonds', 'melonDS', 'Nintendo DS', 'net.kuribo64.melonDS', ('melonds',)),
    ('eden', 'Eden', 'Nintendo Switch', 'dev.eden_emu.eden', ('eden',)),
    ('ryujinx', 'Ryujinx', 'Nintendo Switch', 'io.github.ryubing.Ryujinx', ('ryujinx', 'Ryujinx')),
    ('xemu', 'xemu', 'Xbox', 'app.xemu.xemu', ('xemu',)),
    ('flycast', 'Flycast', 'Dreamcast / Naomi', 'org.flycast.Flycast', ('flycast',)),
    ('vita3k', 'Vita3K', 'PS Vita', '', ('vita3k', 'Vita3K')),
    ('switch2', 'Switch 2 Forks', 'Nintendo Switch 2', '', ('eglantine', 'lichii', 'orchid', 'selevet', 'pokedinner', 'droplet')),
)

DEFAULT_SYNC_PREFS = {
    'prefer_emudeck': True,
    'conflict_policy': 'newer',
    'easy_categories': ['sync', 'partidas', 'bios', 'configuraciones'],
    'custom_routes': {},
}


def load_sync_prefs(store) -> dict:
    path = store.root / 'sync-prefs.json'
    saved = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                saved = raw
        except (OSError, ValueError):
            pass
    prefs = {**DEFAULT_SYNC_PREFS, **saved}
    if prefs.get('conflict_policy') not in ('newer', 'skip', 'overwrite'):
        prefs['conflict_policy'] = 'newer'
    cats = prefs.get('easy_categories')
    if not isinstance(cats, list):
        prefs['easy_categories'] = list(DEFAULT_SYNC_PREFS['easy_categories'])
    else:
        prefs['easy_categories'] = [c for c in cats if c in CATEGORY_BY_ID]
    if not isinstance(prefs.get('custom_routes'), dict):
        prefs['custom_routes'] = {}
    prefs['prefer_emudeck'] = bool(prefs.get('prefer_emudeck', True))
    return prefs


def save_sync_prefs(store, updates: dict) -> dict:
    current = load_sync_prefs(store)
    if 'prefer_emudeck' in updates:
        current['prefer_emudeck'] = bool(updates['prefer_emudeck'])
    if updates.get('conflict_policy') in ('newer', 'skip', 'overwrite'):
        current['conflict_policy'] = updates['conflict_policy']
    if isinstance(updates.get('easy_categories'), list):
        current['easy_categories'] = [str(c) for c in updates['easy_categories'] if str(c) in CATEGORY_BY_ID]
    if isinstance(updates.get('custom_routes'), dict):
        clean_routes = {}
        for k, v in updates['custom_routes'].items():
            if k in CATEGORY_BY_ID and isinstance(v, str) and v.strip().startswith('/'):
                clean_routes[k] = v.strip()[:512]
        current['custom_routes'] = clean_routes
    store.root.mkdir(parents=True, exist_ok=True)
    atomic_json(store.root / 'sync-prefs.json', current)
    return current


def safety_reserve_bytes(total_bytes: int) -> int:
    """Reserve 3% of partition capacity clamped to [1 GiB, 2 GiB] so SteamOS never hits 0% free."""
    if total_bytes <= 0:
        return MIN_RESERVE_BYTES
    pct = int(total_bytes * 0.03)
    return max(MIN_RESERVE_BYTES, min(MAX_RESERVE_BYTES, pct))


def _existing_ancestor(path: pathlib.Path) -> pathlib.Path:
    cur = path
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    return cur


def volume_info(path: pathlib.Path, label: str = '', kind: str = 'disk') -> dict | None:
    try:
        anc = _existing_ancestor(path)
        usage = shutil.disk_usage(anc)
        st = anc.stat()
        reserve = safety_reserve_bytes(usage.total)
        usable = max(0, usage.free - reserve)
        used_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
        return {
            'id': str(st.st_dev),
            'label': label or anc.name or str(anc),
            'kind': kind,
            'path': str(path),
            'mount': str(anc),
            'total_bytes': int(usage.total),
            'used_bytes': int(usage.used),
            'free_bytes': int(usage.free),
            'reserve_bytes': int(reserve),
            'usable_bytes': int(usable),
            'used_percent': used_pct,
            'low_space': usage.free < reserve * 2 or used_pct >= 92.0,
        }
    except OSError:
        return None


def storage_volumes(home: pathlib.Path | None = None) -> list[dict]:
    """List internal SteamOS NVMe + mounted microSD / external drives (deduplicated by device ID)."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    vols: list[dict] = []
    seen_devs: set[str] = set()

    def add(p: pathlib.Path, label: str, kind: str):
        info = volume_info(p, label=label, kind=kind)
        if not info or info['id'] in seen_devs:
            return
        seen_devs.add(info['id'])
        vols.append(info)

    add(home, 'Almacenamiento interno (NVMe)', 'internal')

    user = getpass.getuser()
    media_bases = [pathlib.Path('/run/media') / user, pathlib.Path('/run/media'), pathlib.Path('/mnt')]
    for base in media_bases:
        if not base.is_dir():
            continue
        try:
            for child in sorted(base.iterdir()):
                if child.name in (user, 'root') or child.name.startswith('.'):
                    continue
                if not child.is_dir():
                    continue
                resolved = child.resolve()
                # Skip tiny tmpfs / pseudo mounts
                info = volume_info(resolved, label=f'microSD / {child.name}', kind='sd')
                if not info or info['total_bytes'] < 256 * 1024**2 or info['id'] in seen_devs:
                    continue
                seen_devs.add(info['id'])
                vols.append(info)
        except OSError:
            continue
    return vols


def _quick_folder_stats(folder: pathlib.Path, max_files: int = 8000) -> dict:
    """Fast bounded scan of a directory to display item count and approximate size without hanging UI."""
    if not folder.is_dir():
        return {'exists': False, 'files': 0, 'bytes': 0, 'truncated': False}
    files = 0
    total = 0
    truncated = False
    stack = [folder]
    try:
        while stack:
            cur = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        if entry.name.startswith('.') or entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(pathlib.Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            files += 1
                            try:
                                total += entry.stat(follow_symlinks=False).st_size
                            except OSError:
                                pass
                            if files >= max_files:
                                truncated = True
                                return {'exists': True, 'files': files, 'bytes': total, 'truncated': True}
            except OSError:
                continue
    except OSError:
        pass
    return {'exists': True, 'files': files, 'bytes': total, 'truncated': truncated}


def detect_esde(home: pathlib.Path | None = None, emudeck: dict | None = None) -> dict:
    """Auto-detect EmulationStation Desktop Edition (ES-DE) installation & assets."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    emudeck = emudeck or emudeck_paths(home)
    candidates = [
        pathlib.Path(emudeck.get('esde', '')),
        home / 'ES-DE',
        home / '.emulationstation',
    ]
    esde_root = next((c for c in candidates if c and str(c) and c.is_dir()), None)
    media_dir = pathlib.Path(emudeck.get('esde_media', home / 'Emulation/tools/downloaded_media'))
    if not media_dir.is_dir() and esde_root:
        alt_media = esde_root / 'downloaded_media'
        if alt_media.is_dir():
            media_dir = alt_media

    def count_children(p: pathlib.Path | None) -> int:
        if not p or not p.is_dir():
            return 0
        try:
            return sum(1 for x in p.iterdir() if not x.name.startswith('.'))
        except OSError:
            return 0

    gamelists = (esde_root / 'gamelists') if esde_root else None
    themes = (esde_root / 'themes') if esde_root else None
    collections = (esde_root / 'collections') if esde_root else None
    settings_dir = (esde_root / 'settings') if esde_root else None

    return {
        'installed': bool(esde_root),
        'root': str(esde_root) if esde_root else str(home / 'ES-DE'),
        'theme': emudeck.get('esde_theme') or '',
        'gamelists_path': str(gamelists) if gamelists else '',
        'themes_path': str(themes) if themes else '',
        'collections_path': str(collections) if collections else '',
        'settings_path': str(settings_dir) if settings_dir else '',
        'media_path': str(media_dir) if media_dir.is_dir() else '',
        'gamelists_count': count_children(gamelists),
        'themes_count': count_children(themes),
        'collections_count': count_children(collections),
        'media_systems_count': count_children(media_dir) if media_dir.is_dir() else 0,
    }


def detect_native_emulators(home: pathlib.Path | None = None, preferences: dict | None = None) -> list[dict]:
    """Detect installed native Linux emulators (EmuDeck launchers, AppImages, Flatpaks, PATH binaries)."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    emudeck = emudeck_paths(home)
    launchers_dir = pathlib.Path(emudeck['launchers'])
    apps_dir = pathlib.Path(emudeck['apps'])
    home_apps = home / 'Applications'
    installed_flatpaks = flatpak_apps()

    appimages: list[pathlib.Path] = []
    for folder in dict.fromkeys((apps_dir, home_apps)):
        if folder.is_dir():
            try:
                appimages.extend(folder.glob('*.AppImage'))
            except OSError:
                pass

    results: list[dict] = []
    for slug, name, systems, flatpak_id, prefixes in KNOWN_EMULATORS:
        source = ''
        command = ''
        installed = False

        # Check EmuDeck launcher script
        for pref in prefixes:
            launcher = launchers_dir / f'{pref}.sh'
            if launcher.is_file():
                installed = True
                source = 'EmuDeck'
                command = str(launcher)
                break

        # Check AppImage
        if not installed:
            for img in appimages:
                low = img.name.lower()
                if any(low.startswith(pref.lower()) for pref in prefixes):
                    installed = True
                    source = 'AppImage'
                    command = str(img)
                    break

        # Check Flatpak
        if not installed and flatpak_id:
            if flatpak_id in installed_flatpaks or (home / '.var/app' / flatpak_id).is_dir():
                installed = True
                source = 'Flatpak'
                command = f'flatpak run {flatpak_id}'

        # Check system binary
        if not installed:
            for pref in prefixes:
                found_bin = shutil.which(pref)
                if found_bin:
                    installed = True
                    source = 'Sistema Linux'
                    command = found_bin
                    break

        results.append({
            'id': slug,
            'name': name,
            'systems': systems,
            'os': 'linux',
            'installed': installed,
            'source': source or 'No instalado',
            'command': command,
            'flatpak_id': flatpak_id,
        })
    return results


def resolve_category_path(category_id: str, store, home: pathlib.Path | None = None) -> tuple[pathlib.Path, str]:
    """Return (resolved_path, origin_label) respecting EmuDeck/ES-DE auto-detection and custom routes."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    prefs = load_sync_prefs(store)
    cat = CATEGORY_BY_ID.get(category_id)
    if not cat:
        raise ValueError(f'Categoría de sincronización desconocida: {category_id}')

    custom = (prefs.get('custom_routes') or {}).get(category_id)
    if custom:
        cand = pathlib.Path(custom).expanduser()
        if cand.is_absolute():
            return cand, 'Ruta personalizada'

    emudeck = emudeck_paths(home)
    esde = detect_esde(home, emudeck)

    if prefs.get('prefer_emudeck', True):
        if cat['emudeck_key'] and emudeck.get('installed'):
            p = pathlib.Path(emudeck[cat['emudeck_key']])
            return p, 'EmuDeck'
        if cat['esde_sub'] and esde.get('installed'):
            p = pathlib.Path(esde['root']) / cat['esde_sub']
            return p, 'ES-DE'

    if category_id == 'ports':
        return layout.ports_folder(home), 'Deck Library'
    return layout.root(home) / cat['decklib_sub'], 'Deck Library'


def is_os_incompatible_for_linux(rel_path: str, policy: str = 'filter_win_bins') -> bool:
    """Return True if a file should be excluded when syncing into Linux/SteamOS."""
    low = rel_path.lower()
    ext = pathlib.PurePosixPath(low).suffix
    parts = [p for p in low.split('/') if p]
    if ext in WINDOWS_ONLY_EXTS:
        return True
    if policy == 'linux_ports_only':
        # Exclude Windows-specific folders when syncing ports to SteamOS
        if any(p in ('windows', 'win64', 'win32', 'x64-windows') for p in parts):
            return True
    if policy == 'emulator_configs_only':
        # Strictly allow only portable configs, shaders, controller mappings & saves — never binaries!
        if ext and ext not in EMULATOR_CONFIG_EXTS:
            return True
    return False


def allowed_advanced_roots(home: pathlib.Path | None = None) -> dict[str, dict]:
    """Return safe, user-selectable target roots for Advanced Sync Mode."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    emudeck = emudeck_paths(home)
    esde = detect_esde(home, emudeck)
    roots: dict[str, dict] = {
        'sync': {'label': 'DeckLibrary / sync', 'path': layout.sync_root(home)},
        'decklibrary': {'label': 'DeckLibrary (raíz)', 'path': layout.root(home)},
    }
    if emudeck.get('installed'):
        roots['emudeck'] = {'label': 'EmuDeck (Emulation)', 'path': pathlib.Path(emudeck['root'])}
    if esde.get('installed'):
        roots['esde'] = {'label': 'EmulationStation (ES-DE)', 'path': pathlib.Path(esde['root'])}
    roots['home'] = {'label': 'Carpeta personal (Home)', 'path': home}

    user = getpass.getuser()
    media_user = pathlib.Path('/run/media') / user
    if media_user.is_dir():
        for child in sorted(media_user.iterdir()):
            if child.is_dir() and not child.name.startswith('.'):
                key = 'sd_' + re.sub(r'[^a-zA-Z0-9_-]+', '_', child.name).lower()
                roots[key] = {'label': f'microSD ({child.name})', 'path': child.resolve()}
    return roots


def resolve_advanced_destination(root_key: str, subpath: str, store, home: pathlib.Path | None = None) -> pathlib.Path:
    """Validate and resolve a custom Advanced Mode target directory safely."""
    roots = allowed_advanced_roots(home)
    if root_key not in roots:
        raise ValueError('Elegir una ubicación de destino válida en la Steam Deck.')
    base = roots[root_key]['path'].resolve()
    clean_sub = (subpath or '').strip().strip('/').replace('\\', '/')
    if not clean_sub:
        target = base
    else:
        parts = [p for p in clean_sub.split('/') if p]
        if len(parts) > 12 or any(p in ('.', '..') or p.startswith('.') or ':' in p or '\x00' in p for p in parts):
            raise ValueError('La subcarpeta de destino contiene caracteres no permitidos.')
        target = base.joinpath(*parts)
    # Prevent escaping outside base or writing into Deck Library internal state
    state_root = store.root.resolve()
    try:
        resolved_anc = _existing_ancestor(target).resolve()
        if not resolved_anc.is_relative_to(base):
            raise ValueError('La ruta de destino queda fuera de la ubicación permitida.')
    except OSError as exc:
        raise ValueError('No se pudo validar la ruta de destino.') from exc
    if target == state_root or state_root in target.parents:
        raise ValueError('No se puede escribir sobre los archivos internos de Deck Library.')
    return target


def preflight_sync_plan(store, request_data: dict, home: pathlib.Path | None = None) -> dict:
    """Server-side Space Guard + path resolution before transferring any bytes."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    layout.ensure(home)
    items = request_data.get('items')
    if not isinstance(items, list) or not items:
        raise ValueError('Seleccionar al menos una categoría o carpeta para sincronizar.')

    planned_items: list[dict] = []
    by_device: dict[str, dict] = {}

    for raw in items[:30]:
        if not isinstance(raw, dict):
            continue
        cat_id = str(raw.get('category') or 'sync')
        needed = int(raw.get('bytes') or 0)
        file_count = int(raw.get('files') or 0)
        mode = str(raw.get('mode') or 'easy')

        if mode == 'advanced' and raw.get('destRoot'):
            dest = resolve_advanced_destination(str(raw.get('destRoot')), str(raw.get('destPath') or ''), store, home)
            origin = f"Avanzado ({raw.get('destRoot')})"
            policy = str(raw.get('osPolicy') or 'filter_win_bins')
        else:
            dest, origin = resolve_category_path(cat_id, store, home)
            policy = CATEGORY_BY_ID.get(cat_id, {}).get('os_policy', 'filter_win_bins')

        vol = volume_info(dest)
        if not vol:
            raise ValueError(f'No se pudo comprobar el espacio libre en {dest}.')
        dev_id = vol['id']
        if dev_id not in by_device:
            by_device[dev_id] = {
                **vol,
                'required_bytes': 0,
                'categories': [],
            }
        by_device[dev_id]['required_bytes'] += max(0, needed)
        by_device[dev_id]['categories'].append(cat_id)

        planned_items.append({
            'category': cat_id,
            'destination': str(dest),
            'origin': origin,
            'os_policy': policy,
            'bytes': max(0, needed),
            'files': max(0, file_count),
            'volume_id': dev_id,
        })

    can_proceed = True
    reasons: list[str] = []
    volumes_out: list[dict] = []
    for dev in by_device.values():
        req = dev['required_bytes']
        usable = dev['usable_bytes']
        free = dev['free_bytes']
        reserve = dev['reserve_bytes']
        remaining_after = free - req
        fits = (req + reserve) <= free
        shortfall = max(0, (req + reserve) - free)
        if not fits:
            can_proceed = False
            reasons.append(
                f"Espacio insuficiente en {dev['mount']}: se requieren {req / 2**30:.2f} GB "
                f"(+ {reserve / 2**30:.1f} GB de margen de seguridad) y solo hay {free / 2**30:.2f} GB libres."
            )
        volumes_out.append({
            'id': dev['id'],
            'mount': dev['mount'],
            'free_bytes': free,
            'total_bytes': dev['total_bytes'],
            'reserve_bytes': reserve,
            'usable_bytes': usable,
            'required_bytes': req,
            'remaining_after_bytes': remaining_after,
            'shortfall_bytes': shortfall,
            'fits': fits,
            'categories': dev['categories'],
        })

    return {
        'ok': True,
        'canProceed': can_proceed,
        'reason': ' '.join(reasons),
        'items': planned_items,
        'volumes': volumes_out,
    }


# Console folders the PC names differently from EmuDeck.
ROM_FOLDERS = {'gamecube': ('gc',), 'nx2': ('switch2',), '3ds': ('n3ds',), 'n3ds': ('3ds',), 'megadrive': ('genesis',), 'genesis': ('megadrive',),
               'ps1': ('psx',), 'playstation': ('psx',), 'pce-cd': ('pcenginecd', 'tg-cd'), 'sfc': ('snes',), 'famicom': ('nes',), 'mame': ('arcade',)}


def _save_links(saves: pathlib.Path, home: pathlib.Path) -> dict[tuple[str, str], pathlib.Path]:
    """EmuDeck's own links, saves/<emulator>/<saves|states|...>, to where each emulator really keeps its files."""
    links: dict[tuple[str, str], pathlib.Path] = {}
    try:
        for emulator in saves.iterdir():
            if not emulator.is_dir() or emulator.is_symlink():
                continue
            for link in emulator.iterdir():
                if link.is_symlink() and link.is_dir():
                    real = link.resolve()
                    if real != home and (real.is_relative_to(home) or real.is_relative_to('/run/media')):
                        links[emulator.name.casefold(), link.name.casefold()] = real
    except OSError:
        pass
    return links


def _bundle_place(category: str, parts: list[str], destination: pathlib.Path, links: dict, archive: pathlib.Path) -> tuple[pathlib.Path, list[str]]:
    """Folder that has to contain a received file, and its path inside it."""
    if category == 'partidas' and links:
        if len(parts) > 2 and (parts[0].casefold(), parts[1].casefold()) in links:
            return links[parts[0].casefold(), parts[1].casefold()], parts[2:]
        # Saves sorted by console: no emulator reads them from EmuDeck's folder, so they are kept apart as a copy.
        return archive, parts
    if category == 'roms' and len(parts) > 1 and not (destination / parts[0]).is_dir():
        for name in ROM_FOLDERS.get(parts[0].casefold(), ()):
            if (destination / name).is_dir():
                return destination, [name, *parts[1:]]
    return destination, parts


def receive_sync_bundle(store, meta: dict, length: int, stream, home: pathlib.Path | None = None) -> dict:
    """Stream a sync ZIP bundle, enforcing Space Guard, OS Guard, and conflict policy."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    layout.ensure(home)
    if not isinstance(meta, dict):
        raise ValueError('Metadatos de sincronización inválidos.')
    if not 0 < length <= MAX_BUNDLE_BYTES + 32 * 1024**2:
        raise ValueError('El paquete supera el límite máximo permitido por envío (16 GiB).')

    cat_id = str(meta.get('category') or 'sync')
    mode = str(meta.get('mode') or 'easy')
    conflict_policy = str(meta.get('conflictPolicy') or load_sync_prefs(store).get('conflict_policy', 'newer'))
    if conflict_policy not in ('newer', 'skip', 'overwrite'):
        conflict_policy = 'newer'

    if mode == 'advanced' and meta.get('destRoot'):
        destination = resolve_advanced_destination(str(meta.get('destRoot')), str(meta.get('destPath') or ''), store, home)
        os_policy = str(meta.get('osPolicy') or 'filter_win_bins')
    else:
        destination, _ = resolve_category_path(cat_id, store, home)
        os_policy = CATEGORY_BY_ID.get(cat_id, {}).get('os_policy', 'filter_win_bins')

    # Check disk space BEFORE even accepting the stream (archive + extracted payload safety check)
    vol = volume_info(destination)
    if not vol:
        raise ValueError('No se pudo verificar el espacio libre del volumen de destino.')
    expected_unpacked = max(length, int(meta.get('totalBytes') or length))
    if expected_unpacked + vol['reserve_bytes'] > vol['free_bytes']:
        raise ValueError(
            f"Sincronización bloqueada por espacio: faltan "
            f"{((expected_unpacked + vol['reserve_bytes']) - vol['free_bytes']) / 2**30:.2f} GB "
            f"para mantener {vol['reserve_bytes'] / 2**30:.1f} GB de margen seguro en {vol['mount']}."
        )

    destination.mkdir(parents=True, exist_ok=True)
    # Stage temporary zip on the same partition only if there is enough headroom; otherwise use /tmp if larger
    stage_parent = destination
    tmp_vol = volume_info(pathlib.Path(tempfile.gettempdir()))
    if (length + expected_unpacked + vol['reserve_bytes'] > vol['free_bytes']) and tmp_vol and (length + 256 * 1024**2 < tmp_vol['free_bytes']):
        stage_parent = pathlib.Path(tempfile.gettempdir())

    copied = 0
    skipped_existing = 0
    skipped_os = 0
    written_bytes = 0
    archived = 0
    links = _save_links(destination, home) if cat_id == 'partidas' and mode != 'advanced' else {}
    save_archive = layout.root(home) / 'partidas'
    backup = store.root / 'sync-backups' / time.strftime('%Y%m%dT%H%M%S')

    with tempfile.TemporaryDirectory(dir=stage_parent, prefix='.deck-sync-') as tmp_dir:
        archive = pathlib.Path(tmp_dir) / 'bundle.zip'
        with archive.open('xb') as out:
            pending = length
            while pending > 0:
                chunk = stream.read(min(pending, 1024**2))
                if not chunk:
                    raise ValueError('La transferencia se interrumpió antes de completarse.')
                out.write(chunk)
                pending -= len(chunk)

        try:
            with ZipFile(archive) as zf:
                members = zf.infolist()
                if len(members) > MAX_BUNDLE_ENTRIES:
                    raise ValueError('El paquete supera el límite de archivos por envío.')
                unpacked_total = sum(m.file_size for m in members if not m.is_dir())
                vol_now = volume_info(destination)
                if vol_now and (unpacked_total + vol_now['reserve_bytes'] > vol_now['free_bytes']):
                    raise ValueError(
                        f"El paquete descomprimido ocupa {unpacked_total / 2**30:.2f} GB y superaría el espacio disponible "
                        f"({vol_now['usable_bytes'] / 2**30:.2f} GB utilizables tras el margen de seguridad)."
                    )

                for member in members:
                    raw_name = member.filename.replace('\\', '/').strip('/')
                    if not raw_name or member.is_dir():
                        continue
                    parts = raw_name.split('/')
                    mode_bits = stat.S_IFMT(member.external_attr >> 16)
                    if (
                        len(raw_name) > 240
                        or len(parts) > 24
                        or any(p in ('', '.', '..') or p.startswith('.') or ':' in p or '\x00' in p for p in parts)
                        or mode_bits not in (0, stat.S_IFREG)
                    ):
                        skipped_os += 1
                        continue

                    if is_os_incompatible_for_linux(raw_name, os_policy):
                        skipped_os += 1
                        continue

                    base, inside = _bundle_place(cat_id, parts, destination, links, save_archive)
                    target = base.joinpath(*inside)
                    if not target.resolve().parent.is_relative_to(base.resolve()):
                        skipped_os += 1
                        continue

                    # Conflict resolution
                    if target.is_file():
                        if conflict_policy == 'skip':
                            skipped_existing += 1
                            continue
                        if conflict_policy == 'newer':
                            try:
                                zip_mtime = time.mktime(member.date_time + (0, 0, -1))
                            except Exception:
                                zip_mtime = 0
                            local_mtime = target.stat().st_mtime
                            if local_mtime >= zip_mtime - 2 and target.stat().st_size == member.file_size:
                                skipped_existing += 1
                                continue
                            if local_mtime > zip_mtime + 2:
                                skipped_existing += 1
                                continue

                    target.parent.mkdir(parents=True, exist_ok=True)
                    if cat_id in ('partidas', 'configuraciones') and target.is_file():
                        # A save is worth more than the space of its previous copy.
                        kept = backup.joinpath(*parts)
                        kept.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, kept)
                    tmp_file = target.parent / f'.{target.name}.syncpart'
                    try:
                        with zf.open(member) as src_f, tmp_file.open('wb') as dst_f:
                            shutil.copyfileobj(src_f, dst_f, length=1024**2)
                        # Preserve executable bit on legitimate Linux AppImages/scripts
                        if target.suffix.lower() in ('.appimage', '.sh'):
                            os.chmod(tmp_file, 0o755)
                        tmp_file.replace(target)
                        try:
                            zip_mtime = time.mktime(member.date_time + (0, 0, -1))
                            os.utime(target, (zip_mtime, zip_mtime))
                        except Exception:
                            pass
                        copied += 1
                        archived += base == save_archive and bool(links)
                        written_bytes += member.file_size
                    finally:
                        tmp_file.unlink(missing_ok=True)
        except BadZipFile as exc:
            raise ValueError('El paquete ZIP recibido está dañado.') from exc

    after_vol = volume_info(destination)
    return {
        'ok': True,
        'category': cat_id,
        'destination': str(destination),
        'copied': copied,
        'skippedExisting': skipped_existing,
        'skippedOs': skipped_os,
        'archived': archived,
        'backup': str(backup) if backup.is_dir() else '',
        'bytes': written_bytes,
        'freeAfter': after_vol['free_bytes'] if after_vol else 0,
    }


def import_local_bios(store, source_path: str, home: pathlib.Path | None = None) -> dict:
    """Import & organize user's OWN local BIOS folder or ZIP into the active BIOS directory (EmuDeck or DeckLibrary)."""
    src = pathlib.Path(source_path).expanduser().resolve()
    if not src.exists():
        raise ValueError('La ruta de BIOS elegida no existe.')
    dest, origin = resolve_category_path('bios', store, home)
    dest.mkdir(parents=True, exist_ok=True)
    vol = volume_info(dest)

    copied = 0
    skipped = 0
    skipped_os = 0
    total_bytes = 0

    if src.is_file() and src.suffix.lower() == '.zip':
        try:
            with ZipFile(src) as zf:
                members = [m for m in zf.infolist() if not m.is_dir()]
                needed = sum(m.file_size for m in members)
                if vol and needed + vol['reserve_bytes'] > vol['free_bytes']:
                    raise ValueError('No hay suficiente espacio libre para importar esas BIOS.')
                for m in members:
                    raw = m.filename.replace('\\', '/').strip('/')
                    parts = [p for p in raw.split('/') if p]
                    if not parts or any(p in ('.', '..') or p.startswith('.') for p in parts):
                        continue
                    # Strip leading "bios/" or "system/" wrapper folder if present
                    if len(parts) > 1 and parts[0].lower() in ('bios', 'system', 'retroarch_system'):
                        parts = parts[1:]
                    rel = '/'.join(parts)
                    if is_os_incompatible_for_linux(rel, 'filter_win_bins'):
                        skipped_os += 1
                        continue
                    out = dest.joinpath(*parts)
                    if out.is_file() and out.stat().st_size == m.file_size:
                        skipped += 1
                        continue
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(m) as rf, out.open('wb') as wf:
                        shutil.copyfileobj(rf, wf, length=512 * 1024)
                    copied += 1
                    total_bytes += m.file_size
        except BadZipFile as exc:
            raise ValueError('El archivo ZIP seleccionado no es válido.') from exc
    elif src.is_dir():
        candidates = [p for p in src.rglob('*') if p.is_file() and not p.is_symlink() and not p.name.startswith('.')]
        needed = sum(p.stat().st_size for p in candidates)
        if vol and needed + vol['reserve_bytes'] > vol['free_bytes']:
            raise ValueError('No hay suficiente espacio libre para importar esa carpeta de BIOS.')
        for p in candidates:
            rel = p.relative_to(src).as_posix()
            if is_os_incompatible_for_linux(rel, 'filter_win_bins'):
                skipped_os += 1
                continue
            out = dest / rel
            if out.is_file() and out.stat().st_size == p.stat().st_size:
                skipped += 1
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
            copied += 1
            total_bytes += p.stat().st_size
    else:
        raise ValueError('Elegir una carpeta o un archivo .zip con los volcados propios de BIOS.')

    return {
        'ok': True,
        'destination': str(dest),
        'origin': origin,
        'copied': copied,
        'skipped': skipped,
        'skipped_os': skipped_os,
        'bytes': total_bytes,
    }


def build_ecosystem_summary(store, home: pathlib.Path | None = None, include_counts: bool = True) -> dict:
    """Complete snapshot of EmuDeck, ES-DE, storage volumes, mirror categories, native emulators & sync prefs."""
    home = pathlib.Path(home or pathlib.Path.home()).resolve()
    layout.ensure(home)
    emudeck = emudeck_paths(home)
    esde = detect_esde(home, emudeck)
    prefs = load_sync_prefs(store)
    volumes = storage_volumes(home)
    emulators = detect_native_emulators(home, load_settings(store))

    categories_out: list[dict] = []
    for cat in MIRROR_CATEGORIES:
        resolved, origin = resolve_category_path(cat['id'], store, home)
        stats = _quick_folder_stats(resolved, max_files=6000) if include_counts else {'exists': resolved.is_dir(), 'files': 0, 'bytes': 0, 'truncated': False}
        vol = volume_info(resolved)
        categories_out.append({
            'id': cat['id'],
            'label': cat['label'],
            'description': cat['description'],
            'enabled': cat['id'] in prefs['easy_categories'],
            'os_policy': cat['os_policy'],
            'path': str(resolved),
            'origin': origin,
            'exists': stats['exists'],
            'files': stats['files'],
            'bytes': stats['bytes'],
            'truncated': stats['truncated'],
            'volume_id': vol['id'] if vol else '',
            'volume_free_bytes': vol['free_bytes'] if vol else 0,
        })

    adv_roots = [
        {'id': k, 'label': v['label'], 'path': str(v['path'])}
        for k, v in allowed_advanced_roots(home).items()
    ]

    bios_cat = next((c for c in categories_out if c['id'] == 'bios'), None)
    saves_cat = next((c for c in categories_out if c['id'] == 'partidas'), None)

    return {
        'os': 'linux',
        'sync_root': str(layout.sync_root(home)),
        'decklibrary_root': str(layout.root(home)),
        'emudeck': emudeck,
        'esde': esde,
        'storage': volumes,
        'emulators': emulators,
        'categories': categories_out,
        'advanced_roots': adv_roots,
        'sync_prefs': prefs,
        'bios_summary': {
            'path': bios_cat['path'] if bios_cat else str(layout.folder('bios', home)),
            'origin': bios_cat['origin'] if bios_cat else 'Deck Library',
            'files': bios_cat['files'] if bios_cat else 0,
            'bytes': bios_cat['bytes'] if bios_cat else 0,
        },
        'saves_summary': {
            'path': saves_cat['path'] if saves_cat else str(layout.folder('partidas', home)),
            'origin': saves_cat['origin'] if saves_cat else 'Deck Library',
            'files': saves_cat['files'] if saves_cat else 0,
            'bytes': saves_cat['bytes'] if saves_cat else 0,
        },
    }
