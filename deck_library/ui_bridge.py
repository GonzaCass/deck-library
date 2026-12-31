"""Local loopback JSON bridge connecting the Rust/Tauri v2 UI to Deck Library's Python engine.

Runs strictly on 127.0.0.1 with an ephemeral port and per-session random bearer token.
Wires real SteamOS Deck Library operations: launching with Deckstop save sync & history,
real favorites in settings.json, Steam shortcut queueing, real preset application,
port installation with live progress, library rescan, real updates check, LAN Deckstop
Receiver auto-start, community requests (`ui_community`) and every tool with a form (`ui_tools`).
"""
from __future__ import annotations

import json
import mimetypes
import os
import pathlib
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, bug_report, cover_thumbs, layout, port_availability, ports, ui_jobs, ui_sound
from .installations import save_settings as save_app_settings, settings as load_app_settings
from .models import Entry, Store, atomic_json
from .ui_community import Community


DEMO_LIBRARY = [
    {
        'id': 'demo-dkb',
        'name': 'Donkey Kong Bananza',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': True,
        'version': 'v1.4.2',
        'size_gb': 14.2,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · PORT NATIVO',
        'profile': 'performance',
        'synced': True,
        'in_steam': True,
        'verified': True,
        'tags': ['Vulkan', 'FSR', 'Steam Deck Verificado'],
        'repository': 'Lucas-blip-png/dkb-pc-recomp',
        'accent': '#ff2e63',
        'note': 'Recompilación nativa de Donkey Kong Bananza con renderizador Vulkan, FSR y perfil de 60 FPS en Steam Deck.',
    },
    {
        'id': 'demo-mkw',
        'name': 'Mario Kart World',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': True,
        'version': 'v1.0.0',
        'size_gb': 18.6,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · PORT NATIVO',
        'profile': 'balanced',
        'synced': True,
        'in_steam': True,
        'verified': True,
        'tags': ['Vulkan', 'NVN2-SPIRV', '60 FPS'],
        'repository': 'adriadam10/mkw-recomp',
        'accent': '#ff2e63',
        'note': 'Recompilación estática de Mario Kart World (Switch 2) con traducción NVN2 a Vulkan.',
    },
    {
        'id': 'demo-oot-longshot',
        'name': 'The Legend of Zelda: Ocarina of Time',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': True,
        'version': 'v3.0.0',
        'size_gb': 4.8,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · LONGSHOT',
        'profile': 'quality',
        'synced': True,
        'in_steam': True,
        'verified': True,
        'tags': ['Vulkan', 'Calidad / Rendimiento', 'Steam Deck'],
        'repository': 'web/longshot',
        'accent': '#f59e0b',
        'note': 'Recompilación nativa Longshot de la edición de Switch 2 con perfiles de Calidad y Rendimiento para Steam Deck.',
    },
    {
        'id': 'demo-orbitals',
        'name': 'Orbitals',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': False,
        'version': 'v0.4.1',
        'size_gb': 6.4,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · LIFTOFF',
        'profile': 'performance',
        'synced': True,
        'in_steam': False,
        'verified': True,
        'tags': ['AppImage', 'Vulkan', 'Deckstop Sync'],
        'repository': 'Dimi-Sama/OrbitalsPCRecomp',
        'accent': '#06b6d4',
        'note': 'Port nativo Liftoff de Orbitals con AppImage para Steam Deck y sincronización de partidas con Deckstop.',
    },
    {
        'id': 'demo-mp4',
        'name': 'Metroid Prime 4: Beyond',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': False,
        'version': 'v1.1.0',
        'size_gb': 15.1,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · APPIMAGE',
        'profile': 'performance',
        'synced': False,
        'in_steam': True,
        'verified': True,
        'tags': ['AppImage', 'Vulkan', 'Gyro'],
        'repository': 'linuxopt/mp4-recomp',
        'accent': '#e11d48',
        'note': 'AppImage autocontenido de Metroid Prime 4: Beyond optimizado para Linux y Steam Deck.',
    },
    {
        'id': 'demo-gtavi',
        'name': 'Grand Theft Auto VI · XSEmu',
        'platform': 'Xbox Series',
        'kind': 'port',
        'favorite': False,
        'version': 'Experimental',
        'size_gb': 0.4,
        'fps': 'Experimental',
        'badge': 'XBOX SERIES · XSEMU',
        'profile': 'compatibility',
        'synced': False,
        'in_steam': False,
        'verified': False,
        'tags': ['Proton', 'GDK Runner', 'Experimental'],
        'repository': 'zortos293/XSEmu',
        'accent': '#22c55e',
        'note': 'Lanzador comunitario XSEmu para capas GDK de Xbox Series X|S usadas con GTA VI.',
    },
]


def _default_prefs() -> dict:
    return {
        'language': 'es',
        'theme': 'dark',
        'animations': True,
        'sounds': True,
        'sound_volume': 0.65,
        'ui_scale': 1.0,
        'sidebar_visible': True,
        'start_page': 'home',
        'buttons': 'xbox',
    }


def _load_prefs(store: Store) -> dict:
    prefs = _default_prefs()
    try:
        app_cfg = load_app_settings(store)
        if 'theme' in app_cfg:
            prefs['theme'] = 'light' if app_cfg['theme'] == 'light' else 'dark'
        if 'animations' in app_cfg:
            prefs['animations'] = bool(app_cfg['animations'])
        from .i18n import detect
        prefs['language'] = detect(app_cfg)
    except Exception:
        pass
    path = store.root / 'ui-prefs.json'
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(saved, dict):
                prefs.update(saved)
        except (OSError, ValueError):
            pass
    return prefs


def _save_prefs(store: Store, updates: dict) -> dict:
    prefs = _load_prefs(store)
    allowed = {'language', 'theme', 'animations', 'sounds', 'sound_volume', 'ui_scale', 'sidebar_visible', 'start_page', 'buttons'}
    for k, v in updates.items():
        if k in allowed:
            prefs[k] = v
    store.root.mkdir(parents=True, exist_ok=True)
    atomic_json(store.root / 'ui-prefs.json', prefs)
    try:
        app_cfg = load_app_settings(store)
        if 'theme' in updates:
            app_cfg['theme'] = prefs['theme']
        if 'animations' in updates:
            app_cfg['animations'] = prefs['animations']
        if 'language' in updates:
            app_cfg['language'] = prefs['language']
            from .i18n import set_language
            set_language(prefs['language'])
        save_app_settings(app_cfg, store)
    except Exception:
        pass
    return prefs


_CANONICAL_CATALOG_PLATFORMS = {
    'pc': 'PC',
    'windows': 'PC',
    'linux': 'PC',
    'dos': 'PC',
    'mac': 'PC',
    'macos': 'PC',
    'ps4': 'PlayStation 4',
    'playstation 4': 'PlayStation 4',
    'ps5': 'PlayStation 5',
    'playstation 5': 'PlayStation 5',
    'vita': 'PS Vita',
    'ps vita': 'PS Vita',
    'psvita': 'PS Vita',
    '3ds': 'Nintendo 3DS',
    'nintendo 3ds': 'Nintendo 3DS',
    'nes': 'NES',
    'famicom': 'NES',
    'gb': 'Game Boy',
    'gbc': 'Game Boy',
    'game boy': 'Game Boy',
    'game boy color': 'Game Boy',
    'gen': 'SEGA',
    'genesis': 'SEGA',
    'mega drive': 'SEGA',
    'megadrive': 'SEGA',
    'sega': 'SEGA',
    'dreamcast': 'Dreamcast',
    'saturn': 'Sega Saturn',
    'arcade': 'Arcade',
    'mame': 'Arcade',
    'neogeo': 'Arcade',
    'mobile': 'Mobile',
    'android': 'Mobile',
    'ios': 'Mobile',
    'xbox one': 'Xbox One',
    'xboxone': 'Xbox One',
}


def _normalize_catalog_platform(raw_cat: str) -> str:
    found = ports.platform_for(raw_cat)
    if found:
        return found
    low = str(raw_cat or '').strip().lower()
    if not low:
        return 'PC'
    if low in _CANONICAL_CATALOG_PLATFORMS:
        return _CANONICAL_CATALOG_PLATFORMS[low]
    if low.startswith('pc,') or low.startswith('pc/'):
        return 'PC'
    for token, canon in _CANONICAL_CATALOG_PLATFORMS.items():
        if token in (low.split(',')[0].strip(), low.split('/')[0].strip()):
            return canon
    if any(k in low for k in ('other', 'utility', 'utilities', 'emulation', '2d game', 'misc', 'homebrew', 'tool')):
        return 'Otros'
    return raw_cat.strip()


def _load_catalog(repo_root: pathlib.Path, store: Store | None = None) -> list[dict]:
    """Merge BUILTIN + user's cached catalog-ports.json + bundled catalog/ports.json cleanly without duplicates."""
    seen: dict[str, dict] = {}
    for raw in ports.BUILTIN:
        cleaned = ports.clean(raw, raw.get('category', ''), 'Deck Library')
        if cleaned:
            cleaned['platform'] = _normalize_catalog_platform(cleaned.get('list') or raw.get('category', ''))
            cleaned['game_title'] = raw.get('game_title') or cleaned.get('game_title') or cleaned['name']
            cleaned['supported_os'] = raw.get('supported_os') or cleaned.get('supported_os') or ['linux', 'windows']
            if raw.get('original_data') and not cleaned.get('original_data'):
                cleaned['original_data'] = raw['original_data']
            seen[cleaned['repository'].lower()] = cleaned

    sources: list[pathlib.Path] = []
    if store is not None:
        cached_cat = store.root / 'catalog-ports.json'
        if cached_cat.is_file():
            sources.append(cached_cat)
    bundled_cat = repo_root / 'catalog' / 'ports.json'
    if bundled_cat.is_file():
        sources.append(bundled_cat)

    for catalog_file in sources:
        try:
            doc = json.loads(catalog_file.read_text(encoding='utf-8'))
            for raw in doc.get('apps', []):
                cleaned = ports.clean(raw, raw.get('category', ''), 'Catálogo')
                if not cleaned:
                    continue
                key = cleaned['repository'].lower()
                if key in seen:
                    if not seen[key].get('icon') and cleaned.get('icon'):
                        seen[key]['icon'] = cleaned['icon']
                    if not seen[key].get('icon_fallback') and cleaned.get('icon_fallback'):
                        seen[key]['icon_fallback'] = cleaned['icon_fallback']
                    for field in ('added_at', 'release_at', 'first_seen'):
                        if not seen[key].get(field) and cleaned.get(field):
                            seen[key][field] = cleaned[field]
                    continue
                cleaned['platform'] = _normalize_catalog_platform(cleaned.get('list') or raw.get('category', ''))
                seen[key] = cleaned
        except (OSError, ValueError):
            pass

    # Repositories added by hand are part of the list too.
    for raw in load_app_settings(store).get('custom_ports', []) if store is not None else []:
        cleaned = ports.clean(raw, raw.get('category', ''), 'Agregado')
        if cleaned and cleaned['repository'].lower() not in seen:
            cleaned['platform'] = _normalize_catalog_platform(cleaned.get('list') or raw.get('category', ''))
            seen[cleaned['repository'].lower()] = cleaned

    items = list(seen.values())

    def sort_key(item: dict):
        plat = item.get('platform', '')
        rank = 0 if plat == 'Switch 2' else (1 if plat == 'Xbox Series' else 2)
        return (rank, (item.get('game_title') or item.get('name') or '').lower())

    items.sort(key=sort_key)
    return items


# Texts written by the program. Names, paths and project notes stay as they are.
SHOWN = {'error', 'message', 'text', 'label', 'note', 'description', 'missing_label', 'missing_reason', 'last_received', 'preview_error', 'reason', 'objective'}


def _localized(value, key: str = ''):
    """The same answer with its interface texts in the chosen language."""
    if isinstance(value, dict):
        return {k: _localized(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_localized(v, key) for v in value]
    if isinstance(value, str) and key in SHOWN:
        from .i18n import translate
        return translate(value)
    return value


FORM_TEXTS = {'title', 'hint', 'confirm', 'detail', 'group', 'intro'}


def _localized_form(value):
    """A tool's form. It has more kinds of text than other answers; what has no translation, such as a game's name, stays the same."""
    from .i18n import translate
    if isinstance(value, dict):
        return {k: '\n'.join(translate(line) for line in v.split('\n')) if k in FORM_TEXTS and isinstance(v, str) else _localized_form(v) for k, v in value.items()}
    return [_localized_form(v) for v in value] if isinstance(value, list) else value


def _preset_name(name: str) -> str:
    """«Game — Equilibrado»: the game's name stays and the profile's is shown in the chosen language."""
    from .i18n import translate
    game, mark, profile = name.rpartition(' — ')
    return game + mark + translate(profile) if mark else name


OWN_STEPS = re.compile(r'^(Descargando|Extrayendo|Desempaquetando|Instalando|Preparando|Compilando|Copiando|Verificando|Comprobando|Buscando|Generando|Convirtiendo|Aplicando|Borrando|En espera)\b')


def _step_text(raw: str, shown: str) -> str:
    """What to show for one line of progress: our own steps as they are, a percentage for the output of build tools."""
    if OWN_STEPS.match(raw):
        return raw[:180]
    base = shown.split(': ', 1)[0].rstrip('…')
    if not OWN_STEPS.match(base) or base.startswith(('Descargando', 'En espera')):
        base = 'Preparando el juego'
    count = re.search(r'(?<![\d.])(\d{1,6})\s*/\s*(\d{1,6})(?![\d.])', raw)
    percent = re.search(r'(?<![\d.])(\d{1,3})(?:\.\d+)?\s?%', raw)
    value = int(count[1]) * 100 // int(count[2]) if count and 0 < int(count[2]) >= int(count[1]) and int(count[2]) > 9 else int(percent[1]) if percent else -1
    return f'{base}: {value} %' if 0 <= value <= 100 else shown if shown.startswith(base) else base + '…'


def _port_date(item: dict) -> float:
    """When a port joined the catalog; its first release when that is not known."""
    return float(item.get('added_at') or item.get('first_seen') or item.get('release_at') or 0)


def _catalog_page(items: list[dict], installed: set[str], query: str = '', platform: str = '', show: str = '', sort: str = '', offset: int = 0, limit: int = 60, blocked=None) -> tuple[int, list[dict]]:
    """Filter and order the catalog. Every word of the query has to appear, in any order."""
    from .port_patterns import CODENAME_REPOS
    if platform and platform != 'All':
        items = [x for x in items if (x.get('platform') or '').lower() == platform.lower()]
    if show == 'installed':
        items = [x for x in items if x['repository'].lower() in installed]
    elif show == 'installable':
        items = [x for x in items if x['repository'].lower() in installed or (blocked(x) or {'status': 'earlier'})['status'] == 'earlier']
    words = query.lower().split()
    if words:
        def text(x: dict) -> str:
            known = CODENAME_REPOS.get(x['repository'].lower())
            return ' '.join(str(v or '') for v in (x.get('name'), x.get('game_title'), x['repository'], x.get('note'), x.get('platform'), known and known[0])).lower()
        items = [x for x in items if all(w in text(x) for w in words)]
    if sort == 'new':
        items = sorted(items, key=lambda x: (-_port_date(x), (x.get('game_title') or x.get('name') or '').lower()))
    elif sort == 'name':
        items = sorted(items, key=lambda x: (x.get('game_title') or x.get('name') or '').lower())
    offset = max(0, offset)
    return len(items), items[offset:offset + max(1, min(limit, 250))]


def _port_icon_cache_base(store: Store, item: dict) -> pathlib.Path | None:
    import hashlib
    from .port_patterns import CODENAME_REPOS, strip_port_noise
    folder = store.root / 'catalog-icons'
    url = item.get('icon') or ''
    mapped = CODENAME_REPOS.get(str(item.get('repository', '')).strip().lower())
    if not url:
        platform = (mapped[1] if mapped else '') or ports.platform_for(item.get('list', '')) or item.get('platform') or ''
        if not platform:
            return None
        resolved_title = (
            item.get('cover_title')
            or item.get('game_title')
            or (mapped[0] if mapped else strip_port_noise(item.get('name', '')))
        )
        key = 'cover:' + platform + ':' + resolved_title
    else:
        key = url
    return folder / hashlib.sha256(key.encode()).hexdigest()


def _cached_port_icon(store: Store, item: dict) -> str:
    base = _port_icon_cache_base(store, item)
    if base is None:
        return ''
    for suffix in ('.png', '.jpg', '.webp', '.ico'):
        cand = base.with_suffix(suffix)
        if cand.is_file():
            return str(cand)
    return ''


def _fetch_port_icon(store: Store, item: dict) -> str:
    """Resolve and cache a port's real cover art into catalog-icons/."""
    existing = _cached_port_icon(store, item)
    if existing:
        return existing
    base = _port_icon_cache_base(store, item)
    if base is None:
        return ''
    missing = base.with_suffix('.none')
    if missing.is_file() and (time.time() - missing.stat().st_mtime) < 1800:
        return ''

    folder = store.root / 'catalog-icons'
    folder.mkdir(parents=True, exist_ok=True)

    def save(data: bytes) -> str:
        if data.startswith(b'\x89PNG'):
            suffix = '.png'
        elif data.startswith(b'\xff\xd8'):
            suffix = '.jpg'
        elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            suffix = '.webp'
        elif data[:4] == b'\x00\x00\x01\x00':
            suffix = '.ico'
        else:
            raise ValueError('imagen no reconocida')
        target = base.with_suffix(suffix)
        target.write_bytes(data)
        missing.unlink(missing_ok=True)
        return str(target)

    from . import cover_provider
    from .port_patterns import CODENAME_REPOS, strip_port_noise

    for candidate in dict.fromkeys(filter(None, (item.get('icon'), item.get('icon_fallback')))):
        try:
            return save(cover_provider.request(candidate, limit=ports.ICON_LIMIT, timeout=10))
        except (OSError, ValueError):
            pass

    mapped = CODENAME_REPOS.get(str(item.get('repository', '')).strip().lower())
    platform = (mapped[1] if mapped else '') or ports.platform_for(item.get('list', '')) or item.get('platform') or ''
    title = (
        item.get('cover_title')
        or item.get('game_title')
        or (mapped[0] if mapped else strip_port_noise(item.get('name', '')))
    )
    if title:
        search_plats = [platform] if platform else []
        if platform == 'Switch 2':
            search_plats.append('Switch')
        for sp in dict.fromkeys(search_plats + ['']):
            try:
                rows = cover_provider.search(title, {'artwork_provider': 'automatic', '_artwork_platform': sp})
                if not rows:
                    continue
                wanted = cover_provider.normalized(title)
                row = next((r for r in rows if cover_provider.normalized(r.get('title', '')) == wanted), None) or rows[0]
                if row and row.get('url'):
                    return save(cover_provider.request(row['url'], limit=ports.ICON_LIMIT, timeout=10))
            except (OSError, ValueError):
                continue

    try:
        missing.write_bytes(b'retry-v3')
    except OSError:
        pass
    return ''


def _load_switch2_emulators(repo_root: pathlib.Path) -> dict:
    path = repo_root / 'catalog' / 'switch2-emulators.json'
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    return {'emulators': []}


def _resolve_cover(entry: Entry) -> str:
    for candidate in (getattr(entry, 'cover', ''), getattr(entry, 'icon', '')):
        if candidate and pathlib.Path(candidate).is_file():
            return str(candidate)
    try:
        from . import artwork
        found = artwork.find_cover(entry)
        if found:
            return str(found)
    except Exception:
        pass
    return ''


def _read_battery() -> dict:
    for name in ('BAT1', 'BAT0'):
        base = pathlib.Path('/sys/class/power_supply') / name
        cap = base / 'capacity'
        if cap.is_file():
            try:
                pct = min(100, max(0, int(cap.read_text().strip())))
                status = (base / 'status').read_text().strip().lower() if (base / 'status').is_file() else ''
                return {'battery_percent': pct, 'charging': 'charging' in status and 'discharging' not in status}
            except (OSError, ValueError):
                pass
    return {'battery_percent': None, 'charging': False}


def _preset_slot(name: str) -> str:
    low = (name or '').lower()
    if any(k in low for k in ('rendimiento', 'performance', '60', 'fps')):
        return 'performance'
    if any(k in low for k in ('calidad', 'quality', 'ultra', 'high')):
        return 'quality'
    if any(k in low for k in ('compat', 'seguro', 'safe')):
        return 'compatibility'
    return 'balanced'


_GAME_FOLDER = re.compile('/decklibrary/(?:%s|recibidos-de-deckstop)/' % '|'.join(layout.SUBFOLDERS))


def _is_non_game_artifact(entry: Entry) -> bool:
    """Filter out old Deck Library Codex/dev checkouts and dead updater shortcuts."""
    meta = entry.metadata or {}
    if meta.get('library_app'):
        return True
    name_low = (entry.name or '').strip().lower()
    src_low = (getattr(entry, 'source', '') or '').strip().lower()
    # Games received from the PC live in ~/DeckLibrary/roms and ~/DeckLibrary/ports: those are games, not copies of the app.
    inside = _GAME_FOLDER.search(src_low)
    if name_low.startswith('deck library') or not inside and ('/deck-library-' in src_low or '/decklibrary' in src_low):
        return True
    if name_low.endswith('updater.exe') and src_low and not pathlib.Path(entry.source).exists():
        return True
    return False


def _missing_for_entry(
    entry: Entry,
    cat_item: dict | None,
    games_pairs: list[tuple[str, str]],
) -> tuple[str, str]:
    """Return (short_badge_label, detailed_reason) if the game/port is missing required files, else ('', '')."""
    src = getattr(entry, 'source', '') or ''
    if src.startswith('/') and not pathlib.Path(src).exists():
        if entry.kind == 'emulated':
            return ('Falta el juego', f'No se encuentra el archivo del juego en {src}')
        return ('Falta archivo', f'No se encuentra el archivo en {src}')

    cmd = getattr(entry, 'command', []) or []
    if cmd and str(cmd[0]).startswith('/') and not pathlib.Path(str(cmd[0])).exists():
        return ('Falta ejecutable', f'No se encuentra el lanzador: {cmd[0]}')

    if cat_item is not None and (entry.kind == 'port' or (entry.metadata or {}).get('port_repository')):
        try:
            reqs = ports.requirements(cat_item, games_pairs) or []
        except Exception:
            reqs = []
        failing = [str(text) for ok_flag, text in reqs if ok_flag is False]
        if failing:
            import re
            combined = ' '.join(failing).lower()
            if re.search(r'\bbios\b', combined):
                return ('Falta BIOS', failing[0])
            if re.search(r'\b(claves?|keys\.txt|prod\.keys|title\.keys)\b', combined):
                return ('Faltan claves', failing[0])
            if re.search(r'(archivos originales|\.nup|\bdisco\b|\brom\b|\biso\b|\bexefs\b|\bcopia\b|\bapk\b)', combined):
                return ('Falta el juego', failing[0])
            return ('Falta configurar', failing[0])
        # Also detect Switch 2 / PC recomp ports that only have a setup/builder AppImage or script without extracted game data yet
        src_name = pathlib.Path(src).name.lower() if src else ''
        if 'setup' in src_name and entry.kind == 'port':
            return ('Falta el juego', 'El port solo tiene el instalador/configurador; falta cargar los archivos originales del juego.')
    return ('', '')


def _entry_to_ui(
    entry: Entry,
    favorites: set[str],
    profiles: dict,
    store: Store | None = None,
    catalog_by_repo: dict | None = None,
    games_pairs: list[tuple[str, str]] | None = None,
) -> dict:
    meta = entry.metadata or {}
    repo = str(meta.get('port_repository') or meta.get('repository') or '')
    cat_item = (catalog_by_repo or {}).get(repo.lower()) if repo else None
    platform = entry.platform or 'Linux'
    if (entry.kind == 'port' or repo) and platform in ('Linux', 'PC', ''):
        platform = str(meta.get('console_platform') or (cat_item or {}).get('platform') or platform)
    cover = _resolve_cover(entry)
    if not cover and cat_item and store is not None:
        cover = _cached_port_icon(store, cat_item)
    missing_label, missing_reason = _missing_for_entry(entry, cat_item, games_pairs or [])
    game_title = ''
    if cat_item and entry.kind == 'port':
        from .port_setup import exact_title, title_of
        title = title_of(cat_item)
        game_title = '' if exact_title(title, entry.name) else title
    return {
        'id': entry.id,
        'name': entry.name,
        'game_title': game_title,
        'platform': platform,
        'kind': entry.kind or 'game',
        'favorite': entry.id in favorites,
        'version': str(meta.get('port_tag') or meta.get('version') or ''),
        'size_gb': meta.get('size_gb'),
        'fps': meta.get('fps') or '60 FPS',
        'badge': f'{platform.upper()} · {"PORT NATIVO" if entry.kind == "port" else "EMULADO"}',
        'profile': profiles.get(entry.id, 'balanced'),
        'synced': bool(meta.get('deckstop_source') or meta.get('synced')),
        'in_steam': bool(meta.get('steam_appid')),
        'verified': bool(meta.get('verified', True)),
        'tags': [t for t in [meta.get('adapter') or 'Vulkan', 'Steam Deck'] if t],
        'repository': repo,
        'cover_path': cover,
        'note': meta.get('note') or (cat_item or {}).get('note') or '',
        'missing_label': missing_label,
        'missing_reason': missing_reason,
    }


def _community_action(community: Community, name: str, body: dict) -> dict:
    actions = {
        'login': community.start_login, 'poll': community.poll_login, 'cancel': community.cancel_login, 'logout': community.logout,
        'request': lambda: community.create(body),
        'read': lambda: community.mark_read(body.get('id', ''), body.get('updated')),
        'answer': lambda: community.answer(body.get('id', ''), str(body.get('state', '')), body.get('note') or ''),
        'delete': lambda: community.delete(body.get('id', '')),
        'diagnostic': lambda: community.diagnostic(body.get('id', '')),
        'report': lambda: community.prepare_report(body), 'report-send': community.send_report,
        'report-save': lambda: community.export_report(str(body.get('folder') or '')),
    }
    return actions[name]()


class BridgeState:
    def __init__(self, store: Store, repo_root: pathlib.Path, demo: bool = False):
        self.store = store
        self.repo_root = repo_root
        self.demo = demo
        self.lock = threading.RLock()
        self.profiles_path = store.root / 'ui-profiles.json'
        self.receiver = None
        self.pairing_code = ''
        self.reload_catalog()
        self.community = Community(store, demo)
        self.switch2_emulators = _load_switch2_emulators(repo_root)
        self.demo_items = [dict(x) for x in DEMO_LIBRARY]
        self.jobs_path = store.root / 'ui-jobs.json'
        self.jobs: dict[str, dict] = {} if demo else ui_jobs.load(self.jobs_path)
        self.player = ui_sound.Player()
        self.job_cancel: dict[str, threading.Event] = {}
        self.port_queue = threading.Lock()
        self.checked_ports: set[str] = set()  # already asked again in this session
        self.published_ports: set[str] = set()  # and found to have a package now
        self.transfer_state: dict = {'active': False, 'done': 0, 'total': 0, 'last_received': ''}
        self.updates_cache: dict = {}
        self._load_cached_updates()
        self._autostart_deckstop_receiver()

    def reload_catalog(self):
        self.catalog_cache = _load_catalog(self.repo_root, self.store)
        self.catalog_by_repo = {c['repository'].lower(): c for c in self.catalog_cache}

    def _on_transfer_progress(self, done: int, total: int):
        with self.lock:
            self.transfer_state = {'active': done < total, 'done': int(done), 'total': int(total), 'last_received': self.transfer_state.get('last_received', '')}

    def _on_transfer_completed(self, entry):
        with self.lock:
            name = getattr(entry, 'name', '') or 'Transferencia recibida'
            self.transfer_state = {'active': False, 'done': 0, 'total': 0, 'last_received': name}

    def _on_synced(self, result: dict):
        """A folder arrived from the PC: say so, and add new games to the library without being asked."""
        from .ecosystem import CATEGORY_BY_ID
        label = CATEGORY_BY_ID.get(result.get('category'), {}).get('label') or 'Archivos'
        with self.lock:
            self.transfer_state = {'active': False, 'done': 0, 'total': 0, 'last_received': f"{label} ({result.get('copied', 0)})"}
        if result.get('copied') and result.get('category') in ('roms', 'ports', 'sync'):
            def scan():
                try:
                    self.rescan_library()
                except Exception:
                    pass
            threading.Thread(target=scan, daemon=True).start()

    def _autostart_deckstop_receiver(self):
        if self.demo:
            return
        peer_file = self.store.root / 'deckstop-link' / 'peer.json'
        if not peer_file.is_file():
            return
        try:
            from .lan_transfer import Receiver
            self.receiver = Receiver(
                self.store,
                persistent=True,
                progress=self._on_transfer_progress,
                completed=self._on_transfer_completed, synced=self._on_synced,
            ).start()
        except Exception:
            self.receiver = None

    def _format_updates(self, raw: dict) -> list[dict]:
        from . import updates
        rows = updates.summary(raw or {}) if hasattr(updates, 'summary') else []
        entries = self.store.load()
        cover_by_repo: dict[str, str] = {}
        cover_by_name: dict[str, str] = {}
        for e in entries:
            c = _resolve_cover(e)
            if not c:
                continue
            repo = str((e.metadata or {}).get('port_repository') or (e.metadata or {}).get('repository') or '').lower()
            if repo:
                cover_by_repo[repo] = c
            cover_by_name[e.name.strip().lower()] = c

        formatted: list[dict] = []
        for idx, row in enumerate(rows):
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            kind, label, data = str(row[0]), str(row[1]), row[2] if isinstance(row[2], dict) else {}
            repo = str(data.get('repository') or '')
            name = str(data.get('name') or ('Deck Library' if kind == 'app' else label))
            installed = str(data.get('installed') or (__version__ if kind == 'app' else ''))
            latest = str(data.get('latest') or data.get('version') or '')
            page = str(data.get('page') or (f'https://github.com/{repo}/releases' if repo else ''))
            notes_raw = str(data.get('notes') or '')
            notes_full = updates.notes_text(notes_raw)[:8000] if hasattr(updates, 'notes_text') and notes_raw else notes_raw[:8000]
            notes_clean = notes_full[:380]
            cover = cover_by_repo.get(repo.lower()) or cover_by_name.get(name.strip().lower()) or ''
            if not cover and repo.lower() in self.catalog_by_repo:
                cover = _cached_port_icon(self.store, self.catalog_by_repo[repo.lower()])
            formatted.append({
                'id': f'{kind}:{repo or name}:{idx}',
                'kind': kind,
                'name': name,
                'label': label,
                'installed': installed,
                'latest': latest,
                'repository': repo,
                'page': page,
                'notes': notes_clean,
                'notes_full': notes_full,
                'cover_path': cover,
                'can_update': kind in ('catalog', 'port') and bool(repo),
                'failed': bool(kind == 'catalog' and self.update_failed(data)),
                'tool': {'app': 'app-update', 'wii': 'wii-update'}.get(kind) or ('project2099-update' if name == 'Project-2099' else ''),
            })
        return formatted

    def update_failed(self, row: dict) -> dict:
        """How the last attempt at this same version ended, or {}. A new version of the port or of Deck Library deserves another try."""
        wanted = str(row.get('repository') or '').lower()
        record = next((r for name, r in ports.records(self.store).items() if name.lower() == wanted), {})
        failed = record.get('update_failed') or {}
        if failed:
            return failed if failed.get('tag') == row.get('latest') and failed.get('app') == __version__ else {}
        return {'reason': ''} if ports.last_working(record) else {}

    def _load_cached_updates(self):
        if self.demo:
            self.updates_cache = {'raw': {}, 'items': []}
            return
        try:
            from . import updates
            cached = updates.cached(self.store) or {}
            self.updates_cache = {
                'raw': cached,
                'items': self._format_updates(cached),
            }
        except Exception:
            self.updates_cache = {'raw': {}, 'items': []}

    def _favorites(self) -> set[str]:
        try:
            cfg = load_app_settings(self.store)
            favs = cfg.get('favorites') or []
            if isinstance(favs, list):
                return {str(x) for x in favs}
        except Exception:
            pass
        return set()

    def _profiles(self) -> dict[str, str]:
        if self.profiles_path.is_file():
            try:
                data = json.loads(self.profiles_path.read_text(encoding='utf-8'))
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items()}
            except (OSError, ValueError):
                pass
        return {}

    def _installed_port_repos(self) -> set[str]:
        repos: set[str] = set()
        try:
            repos.update(key.lower() for key in ports.records(self.store))
        except (OSError, ValueError):
            pass
        for entry in self.store.load():
            repo = (entry.metadata or {}).get('port_repository')
            if repo and entry.kind == 'port':
                repos.add(str(repo).lower())
        return repos

    def recent_ids(self) -> list[str]:
        if self.demo:
            return [x['id'] for x in self.demo_items[:5]]
        try:
            from . import history
            if hasattr(history, 'recent'):
                return [str(x) for x in history.recent(self.store)][:12]
        except Exception:
            pass
        played = self.store.root / 'played.json'
        if played.is_file():
            try:
                data = json.loads(played.read_text(encoding='utf-8'))
                if isinstance(data, list):
                    return [str(x) for x in data][:12]
                if isinstance(data, dict):
                    ordered = sorted(data.items(), key=lambda kv: kv[1] if isinstance(kv[1], (int, float)) else 0, reverse=True)
                    return [str(k) for k, _ in ordered][:12]
            except (OSError, ValueError):
                pass
        return []

    def library(self) -> list[dict]:
        entries = self.store.load()
        if self.demo:
            return self.demo_items
        hidden_ids: set[str] = set()
        try:
            from . import library_view
            cfg = load_app_settings(self.store)
            prefer_ports = bool(cfg.get('prefer_ports', True))
            exclusions = tuple(cfg.get('association_exclusions') or ())
            hidden_ids = {str(x) for x in (cfg.get('hidden_entries') or [])}
            entries, _ = library_view.visible_entries(entries, prefer_ports=prefer_ports, association_exclusions=exclusions)
        except Exception:
            entries = [e for e in entries if not (e.metadata or {}).get('library_app')]
        if hidden_ids:
            entries = [e for e in entries if e.id not in hidden_ids]
        entries = [e for e in entries if not _is_non_game_artifact(e)]
        all_games_pairs = [(e.name, getattr(e, 'source', '')) for e in self.store.load()]
        favs = self._favorites()
        profs = self._profiles()
        return [_entry_to_ui(e, favs, profs, self.store, self.catalog_by_repo, all_games_pairs) for e in entries]

    def hidden_games(self) -> list[dict]:
        try:
            cfg = load_app_settings(self.store)
            hidden_ids = {str(x) for x in (cfg.get('hidden_entries') or [])}
        except Exception:
            return []
        if not hidden_ids:
            return []
        return [
            {'id': e.id, 'name': e.name, 'platform': e.platform or 'Linux', 'kind': e.kind or 'game'}
            for e in self.store.load()
            if e.id in hidden_ids
        ]

    def locate_info(self, game_id: str) -> dict:
        """Where a port whose files moved might be now: receipts of known ports, or the same executable name in port folders."""
        from . import port_locations
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)
        if entry.kind != 'port':
            return {'supported': False, 'problem': '', 'candidates': []}
        repo = (entry.metadata or {}).get('port_repository', '')
        try:
            found = port_locations.candidates(repo, self.store) if repo else port_locations.manual_candidates(entry, self.store)
        except (OSError, ValueError):
            found = []
        return {'supported': True, 'problem': port_locations.problem(entry, self.store), 'candidates': [str(p) for p in found][:10]}

    def locate(self, game_id: str, path: str) -> dict:
        from . import port_locations
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)
        if entry.kind != 'port':
            raise ValueError('Solo se puede ubicar la carpeta de un port.')
        if not path.strip():
            raise ValueError('Elegir la carpeta donde está instalado el port.')
        with self.lock:
            port_locations.link_entry(entry, path.strip(), self.store)
        return {'id': game_id, 'located': True, 'library': self.library()}

    def set_game_hidden(self, game_id: str, hidden: bool) -> dict:
        from . import game_removal
        updated = game_removal.set_hidden(game_id, bool(hidden), self.store)
        return {'id': game_id, 'hidden': bool(hidden), 'hidden_count': len(updated), 'library': self.library()}

    def _applied_preset_record(self, game_id: str) -> dict | None:
        p = self.store.root / 'applied-presets' / f'{game_id}.json'
        if not p.is_file():
            return None
        try:
            return json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def game_detail(self, game_id: str) -> dict:
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None and self.demo:
            # Preview data has no files on disk: the page still opens, with no profiles to apply.
            item = next((x for x in self.demo_items if x['id'] == game_id), None)
            if item is not None:
                return {'id': item['id'], 'name': item.get('name', ''), 'adapter': '', 'source': '', 'cwd': '',
                        'applied_preset_id': '', 'can_restore': False, 'presets': [], 'diagnostics': [], 'native_ports': []}
        if entry is None:
            raise KeyError(game_id)
        from . import presets
        adapter = presets.adapter_for(entry)
        applied_rec = self._applied_preset_record(entry.id) or {}
        applied_id = str(applied_rec.get('preset') or '')
        can_restore = bool(applied_rec.get('backup') and pathlib.Path(applied_rec['backup']).is_dir())
        preset_rows: list[dict] = []
        try:
            recs = presets.recommended(entry, self.store) or []
        except Exception:
            recs = []
        for p in recs:
            if not isinstance(p, dict) or not p.get('id'):
                continue
            auto = presets.automatic(p) if hasattr(presets, 'automatic') else bool(p.get('settings'))
            changes_count = 0
            target_path = ''
            preview_err = ''
            if auto:
                try:
                    tpath, ch = presets.preview(entry, p)
                    target_path = str(tpath)
                    changes_count = len(ch)
                except Exception as exc:
                    preview_err = str(exc)
            preset_rows.append({
                'id': p['id'],
                'name': _preset_name(p.get('name') or p['id']),
                'objective': p.get('objective') or '',
                'notes': p.get('notes') or '',
                'instructions': p.get('instructions') or '',
                'automatic': bool(auto),
                'status': (p.get('tested') or {}).get('status') or '',
                'changes_count': changes_count,
                'target_path': target_path,
                'preview_error': preview_err,
                'applied': p['id'] == applied_id,
            })

        diagnostics: list[dict] = []
        src = getattr(entry, 'source', '') or ''
        if src:
            exists = pathlib.Path(src).exists()
            diagnostics.append({'ok': exists, 'text': f'Archivo origen: {src}' if exists else f'No se encuentra: {src}'})
        cmd = getattr(entry, 'command', []) or []
        if cmd:
            exe = cmd[0]
            exe_ok = pathlib.Path(exe).exists() if str(exe).startswith('/') else True
            diagnostics.append({'ok': exe_ok, 'text': f'Lanzador: {exe}'})
        diagnostics.append({'ok': True, 'text': f'Adaptador de ajustes: {adapter}'})
        diagnostics.append({'ok': bool((entry.metadata or {}).get('steam_appid')), 'text': 'En Steam' if (entry.metadata or {}).get('steam_appid') else 'Aún no agregado a Steam'})

        from .runtime import checked_run
        run = checked_run(entry, self.store)
        return {
            'id': entry.id,
            'name': entry.name,
            'last_crash': {'seconds': int(run.get('seconds') or 0), 'at': run.get('at') or 0, 'reported': str(run.get('reported') or '')} if run.get('crashed') else None,
            'adapter': adapter,
            'source': src,
            'cwd': getattr(entry, 'cwd', '') or '',
            'applied_preset_id': applied_id,
            'can_restore': can_restore,
            'presets': preset_rows,
            'diagnostics': diagnostics,
            'native_ports': self._native_ports(entry),
        }

    def _native_ports(self, entry: Entry) -> list[dict]:
        from . import port_setup
        try:
            installed = self._installed_port_repos()
            offered = [x for x in self.catalog_cache if x['repository'].lower() in installed or not self.availability(x)]
            return port_setup.native_ports(entry, offered, self.store)
        except (OSError, ValueError):
            return []

    def apply_preset(self, game_id: str, preset_id: str) -> dict:
        with self.lock:
            entry = next((e for e in self.store.load() if e.id == game_id), None)
            if entry is None:
                raise KeyError(game_id)
            from . import presets
            candidates = list(presets.recommended(entry, self.store) or []) + list(presets.catalog(self.store) or [])
            chosen = next((p for p in candidates if isinstance(p, dict) and p.get('id') == preset_id), None)
            if chosen is None:
                raise ValueError('No se encontró el perfil seleccionado.')
            result = presets.apply(entry, chosen, self.store)
            return {
                'applied': True,
                'preset_id': chosen['id'],
                'preset_name': chosen.get('name') or chosen['id'],
                'changes': int(result.get('changes', 0)),
                'backup': str(result.get('backup', '')),
            }

    def restore_preset(self, game_id: str) -> dict:
        with self.lock:
            entry = next((e for e in self.store.load() if e.id == game_id), None)
            if entry is None:
                raise KeyError(game_id)
            from . import presets
            backup = presets.restore(entry, self.store)
            return {'restored': True, 'backup': str(backup)}

    def search_covers(self, game_id: str) -> dict:
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)
        from . import cover_provider
        prefs = load_app_settings(self.store)
        title = cover_provider.title_for(entry)
        rows = cover_provider.search(title, {**prefs, '_artwork_platform': entry.platform}, merge=True)
        clean = [
            {
                'title': str(r.get('title') or title),
                'url': str(r.get('url') or ''),
                'provider': str(r.get('provider') or ''),
                'page': str(r.get('page') or ''),
            }
            for r in (rows or [])[:12]
            if r.get('url')
        ]
        return {'query': title, 'items': clean}

    def set_cover(self, game_id: str, url: str, provider: str = '', page: str = '') -> dict:
        with self.lock:
            entries = self.store.load()
            entry = next((e for e in entries if e.id == game_id), None)
            if entry is None:
                raise KeyError(game_id)
            from . import cover_provider
            local_path = cover_provider.download({'url': url, 'provider': provider, 'page': page}, self.store)
            entry.cover = str(local_path)
            if provider or page:
                entry.metadata['artwork'] = {'provider': provider, 'page': page}
            self.store.save(entries)
            return {'id': entry.id, 'cover_path': str(local_path)}

    def open_folder(self, game_id: str) -> dict:
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)
        folder = None
        for cand in (getattr(entry, 'cwd', ''), str(pathlib.Path(entry.source).parent) if getattr(entry, 'source', '') else ''):
            if cand and pathlib.Path(cand).is_dir():
                folder = cand
                break
        if not folder:
            raise ValueError('No se encontró una carpeta local para este juego.')
        env = dict(os.environ)
        env.pop('LD_LIBRARY_PATH', None)
        subprocess.Popen(['xdg-open', folder], env=env, start_new_session=True)
        return {'opened': True, 'folder': folder}

    def toggle_favorite(self, game_id: str) -> dict:
        with self.lock:
            if self.demo or not self.store.load():
                for item in self.demo_items:
                    if item['id'] == game_id:
                        item['favorite'] = not item['favorite']
                        return {'id': game_id, 'favorite': item['favorite']}
                raise KeyError(game_id)
            cfg = load_app_settings(self.store)
            favs = set(str(x) for x in (cfg.get('favorites') or []))
            if game_id in favs:
                favs.remove(game_id)
                state = False
            else:
                favs.add(game_id)
                state = True
            cfg['favorites'] = sorted(favs)
            save_app_settings(cfg, self.store)
            return {'id': game_id, 'favorite': state}

    def set_profile(self, game_id: str, profile: str) -> dict:
        if profile not in ('balanced', 'performance', 'quality', 'compatibility'):
            raise ValueError('Perfil no válido')
        with self.lock:
            if self.demo or not self.store.load():
                for item in self.demo_items:
                    if item['id'] == game_id:
                        item['profile'] = profile
                        return {'id': game_id, 'profile': profile, 'applied': True, 'preset_name': profile}
                raise KeyError(game_id)
            entry = next((e for e in self.store.load() if e.id == game_id), None)
            if entry is None:
                raise KeyError(game_id)
            applied = False
            preset_name = ''
            note = ''
            try:
                from . import presets
                recs = presets.recommended(entry, self.store) or []
                chosen = next((p for p in recs if _preset_slot(p.get('name', '')) == profile), None)
                if chosen is None and recs:
                    chosen = recs[0]
                if chosen is not None:
                    presets.apply(entry, chosen, self.store)
                    applied = True
                    preset_name = str(chosen.get('name') or profile)
            except Exception as exc:
                note = str(exc)
            profs = self._profiles()
            profs[game_id] = profile
            self.store.root.mkdir(parents=True, exist_ok=True)
            atomic_json(self.profiles_path, profs)
            return {'id': game_id, 'profile': profile, 'applied': applied, 'preset_name': preset_name, 'note': note}

    def add_to_steam(self, game_id: str) -> dict:
        if self.demo or not self.store.load():
            for item in self.demo_items:
                if item['id'] == game_id:
                    item['in_steam'] = True
                    return {'state': 'demo', 'in_steam': True, 'message': 'Agregado a la cola de Steam (demo)'}
            raise KeyError(game_id)
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)
        from . import service, steam
        accounts = steam.find_accounts()
        if not accounts:
            raise ValueError('No se encontró ninguna cuenta de Steam en esta Deck.')
        res = service.queue_entries([entry], accounts[0], self.store)
        return {'state': res.get('state', 'pending'), 'count': res.get('count', 1), 'in_steam': True}

    def rescan_library(self) -> dict:
        if self.demo:
            return {'added': 0, 'total': len(self.demo_items), 'library': self.demo_items}
        from . import discovery, rom_locations
        from .steam_inventory import merge_steam
        prefs = load_app_settings(self.store)
        before = len(self.library())
        found = rom_locations.filter_forgotten(discovery.scan(preferences=prefs), self.store)
        merged = self.store.merge(found, overwrite=False) if found else self.store.load()
        try:
            entries = merge_steam(merged, ignored_shortcuts=rom_locations.ignored_shortcuts(self.store))
            self.store.save(entries)
        except Exception:
            pass
        after_list = self.library()
        return {'added': max(0, len(after_list) - before), 'total': len(after_list), 'library': after_list}

    def install_port(self, repository: str, game: str = '', version: str = '') -> dict:
        """Install or update a port. `game` is the library entry whose file has to be used as the original; `version`, a published tag instead of the latest."""
        source = next((e.source for e in self.store.load() if e.id == game and e.kind == 'emulated'), '') if game else ''
        repo_key = repository.strip().lower()
        item = self.catalog_by_repo.get(repo_key) or {'name': repository.strip(), 'repository': repository.strip()}
        if self.demo:
            return {'repository': item['repository'], 'name': item.get('game_title') or item['name'], 'status': 'error',
                    'message': 'La demostración no instala ports.', 'game_id': '', 'started_at': time.time()}

        from .port_setup import find_record
        port_known = bool(find_record(self.store, item['repository'])[1])
        first = 'Descargando la versión elegida…' if version else 'Descargando la última versión…'

        def work(progress, cancel):
            from . import port_setup, updates
            from .port_removal import in_use
            started = time.time()
            pending = updates.offer(self.store, item['repository'])
            known_name, previous = port_setup.find_record(self.store, item['repository'])
            target = {**item, 'repository': known_name} if previous else item
            missing = False
            if previous:
                try:
                    current = ports.folder_for(previous)
                    missing = not current.is_dir()
                except ValueError:
                    current, missing = None, True
                if current and not missing and in_use([current]):
                    raise ValueError('Cerrar el juego antes de actualizarlo.')
            # A chosen version whose folder is gone comes back as it was.
            wanted = version or (str(previous.get('tag') or '') if missing and previous.get('held') else '')
            progress(first)
            install_root = ports.ports_root()
            record = ports.install(target, self.store, install_root, progress, cancel=cancel, replace=bool(previous), reinstall_missing=missing, **({'tag': wanted} if wanted else {}))
            since = started if previous and not missing else None
            old = port_setup.replaced_folder(record, started) if since else None
            self._add_port_entries(item, record)
            try:
                result = self._finish_port(item, progress, cancel, since=since)
            except ports.Cancelled:
                self._undo_update(item, previous, old, pending)
                raise
            if result['status'] == 'error' and previous:
                result['tag'] = str(record.get('tag') or '')
                result['from_tag'] = str(previous.get('tag') or '')
                if self._undo_update(item, previous, old, pending, record, result['reason']):
                    result['message'] = ('No se pudo preparar la versión elegida. Se volvió a la que estaba instalada.' if version else
                                         'No se pudo preparar la versión nueva. Se volvió a la anterior y la actualización sigue pendiente.')
                return result
            try:
                if record.get('tag'):
                    updates.port_completed(self.store, record['repository'], record['tag'])
                    self._load_cached_updates()
            except Exception:
                pass
            if source and result['status'] == 'needs_files':
                port_setup.use(item, source, self.store, progress, cancel, load_app_settings(self.store))
                result = self._finish_port(item, progress, cancel)
            if result['status'] == 'done':
                self.tidy_versions(record['repository'], progress)
            return result

        return self._port_job(item, work, first, 'update' if port_known and not version else 'install', version)

    def tidy_versions(self, repository: str = '', progress=None):
        """Free the space of earlier versions of the ports. The caller holds `port_queue`."""
        from . import port_versions
        try:
            port_versions.tidy(self.store, repository, progress=progress)
        except Exception as error:  # the update itself went well
            print('port versions:', error, file=sys.stderr)

    def _undo_update(self, item: dict, previous: dict | None, old, pending: dict | None, failed: dict | None = None, reason: str = '') -> bool:
        """Put the earlier version of a port back after an update that did not finish, and keep the update on the list."""
        from . import updates
        if not previous:
            return False
        previous = dict(previous)
        if failed:
            previous['update_failed'] = {'tag': str(failed.get('tag') or ''), 'reason': reason, 'at': time.time(), 'app': __version__}
        try:
            if old is None:
                raise ValueError('No se encuentra la versión anterior del port.')
            ports.restore(previous['repository'], previous, old, self.store)
            self._add_port_entries(item, previous)
            back = True
        except (OSError, ValueError) as error:
            print('port update:', error, file=sys.stderr)
            back = False
        try:
            updates.put_back(self.store, pending)
        except (OSError, ValueError):
            pass
        self._load_cached_updates()
        return back

    def _port_job(self, item: dict, work, message: str, kind: str = 'tool', version: str = '') -> dict:
        """Run one long task of a port in the background. They share ports.json, so they go one at a time."""
        repo_key = item['repository'].lower()
        with self.lock:
            existing_job = self.jobs.get(repo_key)
            if existing_job and existing_job.get('status') == 'running':
                return existing_job
            waiting = any(j.get('status') == 'running' for j in self.jobs.values())
            job = {
                'repository': item['repository'],
                'name': item.get('game_title') or item['name'],
                'status': 'running',
                'message': 'En espera: termina otra instalación…' if waiting else message,
                'game_id': '',
                'started_at': time.time(),
                'finished_at': 0,
                'kind': kind,
                'version': version,
                'percent': None,
                'seen': False,
                'log': [],
            }
            ui_jobs.note(job, job['message'])
            self.jobs[repo_key] = job
            self._save_jobs()
            cancel = self.job_cancel[repo_key] = threading.Event()

        def progress(msg):
            if isinstance(msg, dict) and msg.get('log'):
                with self.lock:
                    ui_jobs.note(job, msg['log'])
                return
            text = msg.get('text') or '' if isinstance(msg, dict) else str(msg)
            if text:
                with self.lock:
                    job['message'] = _step_text(text, job['message'])
                    job['percent'] = ui_jobs.percent_of(job['message'])
                    ui_jobs.note(job, text)

        def run():
            with self.port_queue:
                try:
                    ports.check_cancel(cancel)
                    ending = work(progress, cancel)
                except ports.Cancelled:
                    ending = {'status': 'cancelled', 'message': 'Cancelado. No se cambió la versión instalada.'}
                except Exception as exc:
                    ending = {'status': 'error', 'message': str(exc)[:400] or type(exc).__name__, 'no_report': isinstance(exc, ports.NoPackage)}
                with self.lock:
                    job.update(ending, finished_at=time.time(), percent=None)
                    ui_jobs.note(job, job['message'])
                    self._save_jobs()
                ui_jobs.notify(job)

        threading.Thread(target=run, daemon=True).start()
        return job

    def _save_jobs(self):
        if self.demo:
            return
        try:
            ui_jobs.save(self.jobs_path, self.jobs)
        except OSError:
            pass  # the task matters more than its record

    def job_list(self) -> list[dict]:
        with self.lock:
            return [ui_jobs.shown(j) for j in self.jobs.values()]

    def job_detail(self, repository: str) -> dict:
        from .i18n import translate
        with self.lock:
            job = ui_jobs.shown(self.jobs[repository.strip().lower()], log=True)
        # Our own steps are translated; the output of a port's build tools stays as it is.
        job['log'] = [[at, translate(text) if OWN_STEPS.match(text) or text == job['message'] else text] for at, text in job['log']]
        return job

    def job_seen(self, repository: str) -> dict:
        with self.lock:
            job = self.jobs.get(repository.strip().lower())
            if job and job['status'] != 'running':
                job['seen'] = True
                self._save_jobs()
        return {'seen': bool(job)}

    def job_report(self, repository: str, send: bool = False) -> dict:
        """The report of a task that failed: what would be sent, or sending it to the project's inbox."""
        key = repository.strip().lower()
        with self.lock:
            job = {**self.jobs[key], 'log': list(self.jobs[key]['log'])}
        if job['status'] != 'error':
            raise ValueError('Solo se reportan las tareas que fallaron.')
        if job.get('no_report'):
            raise ValueError('El proyecto no publica un paquete para instalar; no es un error de Deck Library.')
        value = bug_report.for_job(job, ports.records(self.store))
        if not send:
            return {'content': json.dumps(value, ensure_ascii=False, indent=2)}
        if job.get('reported'):
            return {'id': job['reported'], 'followed': False}
        result = self.community.send(value)
        with self.lock:
            self.jobs[key]['reported'] = result['id']
            self._save_jobs()
        return result

    def cancel_port(self, repository: str) -> dict:
        event = self.job_cancel.get(repository.strip().lower())
        if event:
            event.set()
        return {'cancelled': bool(event)}

    def _game_id_for(self, repository: str) -> str:
        return next((e.id for e in self.store.load() if str((e.metadata or {}).get('port_repository') or '').lower() == repository.lower()), '')

    def _finish_port(self, item: dict, progress, cancel, since=None) -> dict:
        """Detect the original and prepare the game; the job ends saying whether the player still has to do something."""
        from . import port_setup
        game_id = self._game_id_for(item['repository'])
        try:
            state = port_setup.finish(item, self.store, progress, cancel, since)
        except ports.Cancelled:
            raise
        except Exception as exc:
            # The download is in place; only the preparation failed, and it can be repeated from the port's page.
            reason = str(exc).strip() or type(exc).__name__
            for line in reason.splitlines()[-12:]:
                progress({'log': line})
            return {'status': 'error', 'game_id': game_id, 'message': 'El port se instaló, pero no se pudo preparar el juego.', 'reason': reason[:600]}
        self._add_port_entries(item, port_setup.find_record(self.store, item['repository'])[1])
        if state['state'] == 'needs_files':
            return {'status': 'needs_files', 'game_id': game_id, 'message': 'Instalado. Falta elegir el juego original.'}
        if state['state'] == 'asks':
            return {'status': 'done', 'game_id': game_id, 'message': 'Instalado. Al abrirlo, el port pide el juego original.'}
        return {'status': 'done', 'game_id': game_id, 'message': state.get('note') or 'Listo para jugar.'}

    def port_covers(self) -> dict[str, str]:
        """The cover each installed port already has in the library."""
        return {str((e.metadata or {}).get('port_repository') or '').lower(): _resolve_cover(e) for e in self.store.load() if e.kind == 'port'}

    def port_setup(self, repository: str) -> dict:
        from . import port_setup
        item = self.catalog_by_repo.get(repository.strip().lower()) or {'name': repository.strip(), 'repository': repository.strip()}
        return {**port_setup.status(item, self.store), 'game_id': self._game_id_for(item['repository'])}

    def port_use(self, repository: str, path: str) -> dict:
        """Give an installed port one of the player's own files and prepare it."""
        from . import port_setup
        item = self.catalog_by_repo.get(repository.strip().lower()) or {'name': repository.strip(), 'repository': repository.strip()}
        if path and not pathlib.Path(path).expanduser().exists():
            raise ValueError('El archivo elegido ya no está en esa ubicación.')

        def work(progress, cancel):
            if path:
                port_setup.use(item, path, self.store, progress, cancel, load_app_settings(self.store))
            result = self._finish_port(item, progress, cancel)
            self._load_cached_updates()
            return result

        return self._port_job(item, work, 'Preparando el juego…', 'prepare')

    def _add_port_entries(self, item: dict, record: dict) -> str:
        repo_key = item['repository'].lower()
        folder = ports.folder_for(record)
        new_entries = []
        if hasattr(ports, 'entries_for'):
            new_entries = list(ports.entries_for(folder, record) or [])
        if not new_entries:
            single = ports.entry_for(folder, record)
            if single is not None:
                new_entries = [single]
        cover_path = _cached_port_icon(self.store, item) or _fetch_port_icon(self.store, item)
        console_plat = item.get('platform') or ''
        first_id = ''
        if new_entries:
            for e in new_entries:
                if console_plat:
                    e.metadata['console_platform'] = console_plat
                if item.get('note') and not e.metadata.get('note'):
                    e.metadata['note'] = item['note']
                if cover_path and not getattr(e, 'cover', ''):
                    e.cover = cover_path
            merged = self.store.merge(new_entries, overwrite=False)
            # Find merged entry ID so the UI can jump straight to it & put it at top of Inicio
            for m in merged:
                if str((m.metadata or {}).get('port_repository') or '').lower() == repo_key:
                    first_id = m.id
                    break
            if not first_id and new_entries:
                first_id = new_entries[0].id
            if first_id:
                try:
                    from . import history
                    history.record(self.store, first_id)
                except Exception:
                    pass
        return first_id

    def availability(self, item: dict) -> dict | None:
        """Why this port cannot be installed as it is, with the port of the same game to use instead."""
        value = port_availability.of(item, self.published_ports)
        if not value:
            return None
        other = self.catalog_by_repo.get(str(value.get('alt') or '').lower())
        return {**{k: v for k, v in value.items() if k not in ('seen_at', 'alt')},
                **({'alternative': {'repository': other['repository'], 'name': other['name']}} if other else {})}

    def check_availability(self, repository: str) -> dict:
        """Look at the project again, in case it has published a package since the catalogue was reviewed."""
        item = self.catalog_by_repo[repository.strip().lower()]
        key = item['repository'].lower()
        if self.availability(item) and key not in self.checked_ports and not self.demo:
            try:
                if port_availability.published(item, self.store):
                    self.published_ports.add(key)
                self.checked_ports.add(key)
            except (OSError, ValueError):
                pass  # without an answer, what is known stays
        return {'availability': self.availability(item)}

    def port_detail(self, repository: str) -> dict:
        repo_key = repository.strip().lower()
        item = self.catalog_by_repo.get(repo_key)
        if not item:
            raise KeyError(repository)
        records_map = {k.lower(): v for k, v in (ports.records(self.store) or {}).items()}
        rec = records_map.get(repo_key)
        entries = self.store.load()
        games_pairs = [(e.name, getattr(e, 'source', '')) for e in entries]
        reqs = []
        try:
            for ok_flag, text in (ports.requirements(item, games_pairs) or []):
                reqs.append({'ok': ok_flag, 'text': str(text)})
        except Exception:
            pass
        game_id = ''
        for e in entries:
            if str((e.metadata or {}).get('port_repository') or '').lower() == repo_key:
                game_id = e.id
                break
        return {
            **item,
            'installed': bool(rec or game_id),
            'installed_tag': str((rec or {}).get('tag') or ''),
            'installed_folder': str(ports.folder_for(rec)) if rec else '',
            'game_id': game_id,
            'cover_path': _cached_port_icon(self.store, item),
            'requirements': reqs,
            'availability': self.availability(item),
        }

    def update_notes(self, repository: str, tag: str = '') -> dict:
        from . import updates
        repo_low = repository.strip().lower()
        cached_items = self.updates_cache.get('items') or []
        match = next((u for u in cached_items if str(u.get('repository', '')).lower() == repo_low), None)
        notes_full = (match or {}).get('notes_full') or ''
        if not notes_full and repository:
            try:
                raw_md = updates.release_notes({'repository': repository, 'latest': tag or (match or {}).get('latest', '')})
                notes_full = updates.notes_text(raw_md) if raw_md else ''
            except Exception:
                notes_full = ''
        return {
            'repository': repository,
            'name': (match or {}).get('name') or repository,
            'installed': (match or {}).get('installed') or '',
            'latest': tag or (match or {}).get('latest') or '',
            'page': (match or {}).get('page') or (f'https://github.com/{repository}/releases' if repository else ''),
            'notes_full': notes_full or 'Sin notas de publicación detalladas en GitHub.',
        }

    def fetch_missing_covers(self, fix_aspect: bool = False) -> dict:
        from . import cover_provider
        import struct

        def is_bad_aspect(path_str: str) -> bool:
            try:
                data = pathlib.Path(path_str).read_bytes()
                w = h = 0
                if data[:8] == b'\x89PNG\r\n\x1a\n':
                    w, h = struct.unpack('>II', data[16:24])
                elif data[:2] == b'\xff\xd8':
                    i = 2
                    while i < len(data) - 9 and data[i] == 0xff:
                        m = data[i + 1]
                        if m in (0xC0, 0xC1, 0xC2):
                            h, w = struct.unpack('>HH', data[i + 5:i + 9])
                            break
                        ln = struct.unpack('>H', data[i + 2:i + 4])[0]
                        i += 2 + ln
                if not h:
                    return False
                # Not a vertical 2:3 cover (PS1 boxes are square) or too small to look sharp on the Deck's screen.
                return w < 300 or (w / h) > 0.82
            except Exception:
                return False

        prefs = load_app_settings(self.store)
        entries = self.store.load()
        updated = 0
        still_missing = 0
        for e in entries:
            if _is_non_game_artifact(e):
                continue
            cur = _resolve_cover(e)
            replacing = bool(cur) and fix_aspect and e.kind != 'minecraft' and is_bad_aspect(cur)
            if cur and not replacing:
                continue
            repo = str((e.metadata or {}).get('port_repository') or '').lower()
            if repo and repo in self.catalog_by_repo and not replacing:
                port_art = _cached_port_icon(self.store, self.catalog_by_repo[repo]) or _fetch_port_icon(self.store, self.catalog_by_repo[repo])
                if port_art:
                    e.cover = port_art
                    updated += 1
                    continue
            try:
                title = cover_provider.title_for(e)
                plat = str((e.metadata or {}).get('console_platform') or e.platform or '')
                rows = cover_provider.search(title, {**prefs, '_artwork_platform': plat}, merge=True)
                # Prefer vertical 2:3 grids (SteamGridDB) over square/wide
                rows = sorted(rows or [], key=lambda r: (0 if r.get('provider') == 'SteamGridDB' else 1))
                if replacing:
                    # An existing cover is only swapped for a vertical grid of the same game, never for another square box.
                    vertical = [r for r in rows if r.get('provider') == 'SteamGridDB' and int(r.get('height') or 0) > int(r.get('width') or 0)]
                    match = cover_provider.best_match(e, vertical)
                    if match:
                        # Several SteamGridDB games with this exact name (Spider-Man 2000 and 2002): too risky to pick one.
                        same = {r.get('game_id') for r in vertical if cover_provider.normalized(r['title']) == cover_provider.normalized(match['title'])}
                        if len(same) > 1:
                            match = None
                    rows = [match] if match else []
                    if not rows:
                        continue
                if rows:
                    local_path = cover_provider.download(rows[0], self.store)
                    if replacing:
                        e.metadata['previous_cover'] = cur  # kept on disk, so the old box can be restored
                    e.cover = str(local_path)
                    e.metadata['artwork'] = {'provider': rows[0].get('provider', ''), 'page': rows[0].get('page', '')}
                    updated += 1
                else:
                    still_missing += 1
            except Exception:
                still_missing += 1
        if updated > 0:
            self.store.save(entries)
        return {'updated': updated, 'still_missing': still_missing, 'library': self.library()}

    def check_updates_now(self) -> dict:
        if self.demo:
            return {'count': 0, 'items': []}
        from . import updates
        prefs = load_app_settings(self.store)
        entries = self.store.load()
        raw = updates.check_all(self.store, prefs, entries, force=True)
        items = self._format_updates(raw)
        self.updates_cache = {'raw': raw, 'items': items}
        errors = [str(e) for e in (raw.get('errors') or [])]
        # GitHub allows 60 anonymous queries an hour per network: past that, some ports could not be checked.
        limited = any(updates.RATE_LIMIT_MESSAGE in e for e in errors)
        return {'count': len(items), 'items': items, 'errors': errors[:20], 'incomplete': bool(errors), 'rate_limited': limited}

    def sync_status(self) -> dict:
        peer_file = self.store.root / 'deckstop-link' / 'peer.json'
        peer = None
        if peer_file.is_file():
            try:
                peer = json.loads(peer_file.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                peer = None
        endpoint = getattr(self.receiver, 'endpoint', '') if self.receiver else ''
        received = []
        try:
            if self.receiver:
                received = list(self.receiver.received_folders() or [])
        except Exception:
            received = []
        return {
            'online': self.demo or bool(peer and self.receiver and not self.receiver.closed.is_set()),
            'paired': bool(peer),
            'peer_name': (peer or {}).get('name') or ('Deckstop PC (LAN)' if self.demo else ''),
            'endpoint': endpoint or ('192.168.88.10:39240' if self.demo else ''),
            'pairing_code': self.pairing_code,
            'received_folders': received,
            'transfer': dict(self.transfer_state),
        }

    def start_pairing(self) -> dict:
        with self.lock:
            if self.demo:
                self.pairing_code = f'{secrets.randbelow(900000) + 100000}'
                return self.sync_status()
            try:
                from .lan_transfer import Receiver
                if self.receiver is None or self.receiver.closed.is_set():
                    self.receiver = Receiver(
                        self.store,
                        persistent=True,
                        progress=self._on_transfer_progress,
                        completed=self._on_transfer_completed, synced=self._on_synced,
                    ).start()
                self.pairing_code = self.receiver.open_pairing()
            except Exception as exc:
                return {**self.sync_status(), 'error': str(exc)}
            return self.sync_status()

    def revoke_pairing(self) -> dict:
        with self.lock:
            self.pairing_code = ''
            if self.receiver:
                try:
                    self.receiver.revoke()
                except Exception:
                    pass
            return self.sync_status()

    def launch_game(self, game_id: str) -> dict:
        if self.demo or not self.store.load():
            item = next((x for x in self.demo_items if x['id'] == game_id), None)
            if not item:
                raise KeyError(game_id)
            return {'launched': True, 'demo': True, 'name': item['name']}
        entry = next((e for e in self.store.load() if e.id == game_id), None)
        if entry is None:
            raise KeyError(game_id)

        def run_real():
            try:
                from . import deck_game_import, deck_game_sync, history
                from .runtime import launch
                prepared = deck_game_import.launch_entry(self.store, entry)
                history.record(self.store, prepared.id)
                deck_game_sync.launch(prepared, self.store, launch)
            except Exception:
                from .runtime import launch
                launch(entry, self.store)

        threading.Thread(target=run_real, daemon=True).start()
        return {'launched': True, 'demo': False, 'name': entry.name}


ART_TYPES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.ico'}
ART_LIMIT = 32 * 1024 * 1024


def _update_on_open(state: BridgeState):
    """What the person chose in «Actualizaciones automáticas». Runs in the background, so the library opens at once."""
    from . import updates
    prefs = load_app_settings(state.store)
    with state.port_queue:
        state.tidy_versions()
    if not prefs.get('check_updates', True):
        return
    try:
        found = updates.check_all(state.store, prefs, state.store.load())
        state._load_cached_updates()
        if prefs.get('auto_update', True) and found.get('app') and state.repo_root == pathlib.Path.home() / 'Applications/DeckLibrary':
            from . import ui_tools
            ui_tools.run(state, 'app-update', '', 'update', {}, background=True)
        if prefs.get('auto_update_ports'):
            for row in found.get('catalog') or []:
                if not state.update_failed(row):
                    state.install_port(row['repository'])
    except Exception as error:  # an update that fails must never keep the library from opening
        print('updates:', error, file=sys.stderr)


def _close_with(parent: int, server) -> None:
    """Stop when the window goes away. Steam's «Exit game» kills it without a chance to stop this process, and would keep waiting for it."""
    while os.getppid() == parent:
        time.sleep(1)
    server.shutdown()


def serve(store: Store | None = None, port: int = 0, demo: bool = False, static_dir: str | None = None, background: bool = False) -> int:
    parent = os.getppid()
    store = store or Store()
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    static_root = pathlib.Path(static_dir).resolve() if static_dir else None
    token = secrets.token_urlsafe(24)
    from .i18n import set_language
    set_language(_load_prefs(store).get('language', 'es'))
    state = BridgeState(store, repo_root, demo=demo)
    if background and not demo:
        threading.Thread(target=_update_on_open, args=(state,), daemon=True).start()

    debug_requests = os.environ.get('DECK_LIBRARY_BRIDGE_DEBUG') == '1'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if debug_requests:
                sys.stderr.write(f'[bridge] {fmt % args}\n')
                sys.stderr.flush()
            return

        def _send(self, code: int, payload: object):
            from . import i18n
            if i18n.language() != 'es':
                payload = _localized(payload)
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Deck-Token')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self, qs=None) -> bool:
            if self.headers.get('X-Deck-Token') == token:
                return True
            if qs and (qs.get('token', [''])[0] == token):
                return True
            return False

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Deck-Token')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.end_headers()

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if not parsed.path.startswith('/api/'):
                if static_root and static_root.is_dir():
                    rel = parsed.path.lstrip('/') or 'index.html'
                    target = (static_root / rel).resolve()
                    if not target.is_relative_to(static_root) or not target.is_file():
                        target = static_root / 'index.html'
                    if target.is_file():
                        mime, _ = mimetypes.guess_type(str(target))
                        data = target.read_bytes()
                        self.send_response(200)
                        self.send_header('Content-Type', mime or 'application/octet-stream')
                        self.send_header('Content-Length', str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                self._send(404, {'error': 'Not found'})
                return
            if not self._authorized(qs):
                self._send(401, {'error': 'Unauthorized'})
                return
            if parsed.path == '/api/health':
                self._send(200, {'ok': True, 'version': __version__, 'demo': state.demo})
                return
            if parsed.path == '/api/state':
                from . import ecosystem
                lib = state.library()
                bat = _read_battery()
                upd_items = state.updates_cache.get('items') or []
                volumes = ecosystem.storage_volumes() if not state.demo else []
                self._send(200, {
                    'version': __version__,
                    'demo': state.demo,
                    'library': lib,
                    'recent_ids': state.recent_ids(),
                    'preferences': _load_prefs(store),
                    'sync': state.sync_status(),
                    'switch2_emulators': state.switch2_emulators,
                    'updates_count': 3 if state.demo else len(upd_items),
                    'updates_items': upd_items,
                    'catalog_count': len(state.catalog_cache),
                    'switch2_ports_count': sum(1 for c in state.catalog_cache if c.get('platform') == 'Switch 2'),
                    'battery_percent': bat['battery_percent'],
                    'charging': bat['charging'],
                    'storage': volumes,
                })
                return
            if parsed.path == '/api/ecosystem':
                from . import ecosystem
                self._send(200, ecosystem.build_ecosystem_summary(store, include_counts=True))
                return
            if parsed.path == '/api/jobs':
                self._send(200, {'jobs': state.job_list()})
                return
            if parsed.path == '/api/job':
                try:
                    self._send(200, state.job_detail(qs.get('repository', [''])[0]))
                except KeyError:
                    self._send(404, {'error': 'Not found'})
                return
            if parsed.path == '/api/community':
                self._send(200, state.community.overview())
                return
            if parsed.path == '/api/tools':
                from . import ui_tools
                try:
                    self._send(200, _localized_form({'tools': ui_tools.available(state, qs.get('scope', ['app'])[0], qs.get('id', [''])[0])}))
                except KeyError:
                    self._send(404, {'error': 'Not found'})
                except ValueError as exc:
                    self._send(400, {'error': str(exc)})
                return
            if parsed.path == '/api/hidden':
                self._send(200, {'items': state.hidden_games()})
                return
            parts = [p for p in parsed.path.split('/') if p]
            if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'game':
                game_id, sub = parts[2], parts[3]
                try:
                    if sub == 'detail':
                        self._send(200, state.game_detail(game_id))
                        return
                    if sub == 'covers':
                        self._send(200, state.search_covers(game_id))
                        return
                    if sub == 'locate':
                        self._send(200, state.locate_info(game_id))
                        return
                except KeyError:
                    self._send(404, {'error': 'Not found'})
                    return
                except Exception as exc:
                    self._send(400, {'error': str(exc)})
                    return
            if parsed.path == '/api/port/detail':
                repo = (qs.get('repo', [''])[0] or '').strip()
                try:
                    self._send(200, state.port_detail(repo))
                except KeyError:
                    self._send(404, {'error': 'Not found'})
                return
            if parsed.path == '/api/port/availability':
                try:
                    self._send(200, state.check_availability(qs.get('repo', [''])[0] or ''))
                except KeyError:
                    self._send(404, {'error': 'Not found'})
                return
            if parsed.path == '/api/updates/notes':
                repo = (qs.get('repo', [''])[0] or '').strip()
                tag = (qs.get('tag', [''])[0] or '').strip()
                self._send(200, state.update_notes(repo, tag))
                return
            if parsed.path == '/api/catalog':
                def arg(name: str) -> str:
                    return (qs.get(name, [''])[0] or '').strip()
                installed_repos = state._installed_port_repos()
                offset, limit = (int(arg(n)) if arg(n).isdigit() else d for n, d in (('offset', 0), ('limit', 60)))
                from .port_setup import runs_here
                available = [x for x in state.catalog_cache if runs_here(x) or x['repository'].lower() in installed_repos]
                total, page = _catalog_page(available, installed_repos, arg('q'), arg('platform'), arg('show'), arg('sort'), offset, limit, state.availability)
                own = state.port_covers() if any(x['repository'].lower() in installed_repos for x in page) else {}
                enriched = [
                    {
                        **x,
                        'installed': x['repository'].lower() in installed_repos,
                        'availability': state.availability(x),
                        'cover_path': own.get(x['repository'].lower()) or _cached_port_icon(store, x),
                    }
                    for x in page
                ]
                counts: dict[str, int] = {}
                for x in available:
                    counts[x.get('platform') or 'PC'] = counts.get(x.get('platform') or 'PC', 0) + 1
                for x in enriched:
                    x['date'] = _port_date(x)
                self._send(200, {'total': total, 'platforms': sorted(counts), 'platform_counts': counts, 'items': enriched,
                                 'installed_count': sum(x['repository'].lower() in installed_repos for x in state.catalog_cache)})
                return
            if parsed.path == '/api/sync/status':
                self._send(200, state.sync_status())
                return
            if parsed.path in ('/api/port/setup', '/api/files'):
                try:
                    if parsed.path == '/api/port/setup':
                        self._send(200, state.port_setup((qs.get('repo', [''])[0] or '').strip()))
                    else:
                        from . import port_setup
                        self._send(200, port_setup.browse((qs.get('path', [''])[0] or '').strip(), (qs.get('ext', [''])[0] or '').split(','), hidden=bool(qs.get('hidden', [''])[0])))
                except (ValueError, OSError) as exc:
                    self._send(400, {'error': str(exc)})
                return
            if parsed.path == '/api/port-art':
                repo = (qs.get('repo', [''])[0] or '').strip().lower()
                item = state.catalog_by_repo.get(repo)
                if not item:
                    self._send(404, {'error': 'Not found'})
                    return
                art_path = _cached_port_icon(store, item) or _fetch_port_icon(store, item)
                if not art_path or not pathlib.Path(art_path).is_file():
                    self._send(404, {'error': 'Sin carátula'})
                    return
                p = cover_thumbs.small(pathlib.Path(art_path), store.root / 'cover-small')
                mime, _ = mimetypes.guess_type(str(p))
                data = p.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', mime or 'application/octet-stream')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'public, max-age=86400')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(data)
                return
            if parsed.path == '/api/art':
                raw_path = (qs.get('path', [''])[0] or '').strip()
                if not raw_path:
                    self._send(400, {'error': 'Missing path'})
                    return
                p = pathlib.Path(raw_path)
                # Covers only: any other file (keys, saves, configuration) is never served, even with the session token.
                if p.suffix.lower() not in ART_TYPES or not p.is_file() or p.stat().st_size > ART_LIMIT:
                    self._send(404, {'error': 'Not found'})
                    return
                if qs.get('size', [''])[0] == 'small':
                    p = cover_thumbs.small(p, store.root / 'cover-small')
                mime, _ = mimetypes.guess_type(str(p))
                data = p.read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', mime or 'application/octet-stream')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(data)
                return
            self._send(404, {'error': 'Not found'})

        def do_POST(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if not self._authorized(qs):
                self._send(401, {'error': 'Unauthorized'})
                return
            length = int(self.headers.get('Content-Length', '0') or '0')
            body = json.loads(self.rfile.read(length).decode('utf-8')) if length > 0 else {}
            try:
                if parsed.path == '/api/settings':
                    self._send(200, _save_prefs(store, body))
                    return
                if parsed.path == '/api/sync/pair':
                    self._send(200, state.start_pairing())
                    return
                if parsed.path == '/api/sync/revoke':
                    self._send(200, state.revoke_pairing())
                    return
                if parsed.path == '/api/ecosystem/rescan':
                    from . import ecosystem
                    self._send(200, ecosystem.build_ecosystem_summary(store, include_counts=True))
                    return
                if parsed.path == '/api/sync/prefs':
                    from . import ecosystem
                    prefs = ecosystem.save_sync_prefs(store, body if isinstance(body, dict) else {})
                    summary = ecosystem.build_ecosystem_summary(store, include_counts=True)
                    summary['sync_prefs'] = prefs
                    self._send(200, summary)
                    return
                if parsed.path == '/api/sync/open-folder':
                    from . import ecosystem
                    raw_path = str(body.get('path') or '').strip()
                    cat_id = str(body.get('category') or '').strip()
                    if cat_id and not raw_path:
                        dest, _ = ecosystem.resolve_category_path(cat_id, store)
                        dest.mkdir(parents=True, exist_ok=True)
                        raw_path = str(dest)
                    p = pathlib.Path(raw_path).expanduser()
                    p.mkdir(parents=True, exist_ok=True)
                    subprocess.Popen(['xdg-open', str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self._send(200, {'ok': True, 'path': str(p)})
                    return
                if parsed.path == '/api/bios/import':
                    from . import ecosystem
                    src = str(body.get('source') or '').strip()
                    if not src:
                        raise ValueError('Ingresar la ruta local de la carpeta o del ZIP con las BIOS.')
                    res = ecosystem.import_local_bios(store, src)
                    self._send(200, res)
                    return
                if parsed.path == '/api/library/scan':
                    self._send(200, state.rescan_library())
                    return
                if parsed.path == '/api/library/fetch-covers':
                    self._send(200, state.fetch_missing_covers(bool(body.get('fix_aspect', False))))
                    return
                if parsed.path == '/api/port/install':
                    self._send(200, state.install_port(str(body.get('repository', '')), str(body.get('game', '')), str(body.get('version', ''))))
                    return
                if parsed.path == '/api/port/use':
                    self._send(200, state.port_use(str(body.get('repository', '')), str(body.get('path', ''))))
                    return
                if parsed.path == '/api/port/cancel':
                    self._send(200, state.cancel_port(str(body.get('repository', ''))))
                    return
                if parsed.path == '/api/job/report':
                    self._send(200, state.job_report(str(body.get('repository', '')), bool(body.get('send'))))
                    return
                if parsed.path == '/api/job/seen':
                    self._send(200, state.job_seen(str(body.get('repository', ''))))
                    return
                if parsed.path == '/api/sound':
                    self._send(200, {'played': state.player.play(str(body.get('name', '')), body.get('volume', 1))})
                    return
                if parsed.path == '/api/updates/check':
                    self._send(200, state.check_updates_now())
                    return
                if parsed.path == '/api/tool/form':
                    from . import ui_tools
                    self._send(200, _localized_form(ui_tools.form(state, str(body.get('tool', '')), str(body.get('target', '')), body.get('values'))))
                    return
                if parsed.path == '/api/tool/run':
                    from . import ui_tools
                    self._send(200, ui_tools.run(state, str(body.get('tool', '')), str(body.get('target', '')), str(body.get('action', '')), body.get('values'), bool(body.get('job'))))
                    return
                if parsed.path.startswith('/api/community/'):
                    self._send(200, _community_action(state.community, parsed.path.rsplit('/', 1)[1], body))
                    return
                parts = [p for p in parsed.path.split('/') if p]
                if len(parts) == 5 and parts[0] == 'api' and parts[1] == 'game' and parts[3] == 'preset' and parts[4] == 'restore':
                    self._send(200, state.restore_preset(parts[2]))
                    return
                if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'game':
                    game_id, action = parts[2], parts[3]
                    if action == 'favorite':
                        self._send(200, state.toggle_favorite(game_id))
                        return
                    if action == 'profile':
                        self._send(200, state.set_profile(game_id, str(body.get('profile', 'balanced'))))
                        return
                    if action == 'preset':
                        self._send(200, state.apply_preset(game_id, str(body.get('preset_id', ''))))
                        return
                    if action == 'cover':
                        self._send(200, state.set_cover(game_id, str(body.get('url', '')), str(body.get('provider', '')), str(body.get('page', ''))))
                        return
                    if action == 'open-folder':
                        self._send(200, state.open_folder(game_id))
                        return
                    if action == 'hide':
                        self._send(200, state.set_game_hidden(game_id, bool(body.get('hidden', True))))
                        return
                    if action == 'play':
                        self._send(200, state.launch_game(game_id))
                        return
                    if action == 'steam':
                        self._send(200, state.add_to_steam(game_id))
                        return
                    if action == 'locate':
                        self._send(200, state.locate(game_id, str(body.get('path', ''))))
                        return
                self._send(404, {'error': 'Not found'})
            except KeyError:
                self._send(404, {'error': 'Not found'})
            except ValueError as exc:
                self._send(400, {'error': str(exc)})
            except Exception as exc:
                self._send(500, {'error': str(exc)})

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        def handle_error(self, request, client_address):
            # The UI closed a page while an image was still loading: nothing went wrong on this side.
            if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
                return
            super().handle_error(request, client_address)

    server = Server(('127.0.0.1', port), Handler)
    actual_port = server.server_address[1]
    if background:
        threading.Thread(target=_close_with, args=(parent, server), daemon=True).start()
    print(json.dumps({'port': actual_port, 'token': token, 'version': __version__}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if state.receiver:
            state.receiver.close()
    return 0
