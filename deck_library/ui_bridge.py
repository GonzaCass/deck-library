"""Local loopback JSON bridge connecting the Rust/Tauri v2 UI to Deck Library's Python engine.

Runs strictly on 127.0.0.1 with an ephemeral port and per-session random bearer token.
Wires real SteamOS Deck Library operations: launching with Deckstop save sync & history,
real favorites in settings.json, Steam shortcut queueing, real preset application,
port installation with live progress, library rescan, real updates check, LAN Deckstop
Receiver auto-start, and a 1-click classic GTK fallback for legacy wizards.
"""
from __future__ import annotations

import json
import mimetypes
import os
import pathlib
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, ports
from .installations import save_settings as save_app_settings, settings as load_app_settings
from .models import Entry, Store, atomic_json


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
        'nav_layout': 'sidebar',
    }


def _load_prefs(store: Store) -> dict:
    prefs = _default_prefs()
    try:
        app_cfg = load_app_settings(store)
        if 'theme' in app_cfg:
            prefs['theme'] = 'light' if app_cfg['theme'] == 'light' else 'dark'
        if 'animations' in app_cfg:
            prefs['animations'] = bool(app_cfg['animations'])
        if 'language' in app_cfg and app_cfg['language'] in ('es', 'en'):
            prefs['language'] = app_cfg['language']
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
    allowed = {'language', 'theme', 'animations', 'sounds', 'sound_volume', 'ui_scale', 'sidebar_visible', 'nav_layout'}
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
                    continue
                cleaned['platform'] = _normalize_catalog_platform(cleaned.get('list') or raw.get('category', ''))
                seen[key] = cleaned
        except (OSError, ValueError):
            pass

    items = list(seen.values())

    def sort_key(item: dict):
        plat = item.get('platform', '')
        rank = 0 if plat == 'Switch 2' else (1 if plat == 'Xbox Series' else 2)
        return (rank, (item.get('game_title') or item.get('name') or '').lower())

    items.sort(key=sort_key)
    return items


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


def _is_non_game_artifact(entry: Entry) -> bool:
    """Filter out old Deck Library Codex/dev checkouts and dead updater shortcuts."""
    meta = entry.metadata or {}
    if meta.get('library_app'):
        return True
    name_low = (entry.name or '').strip().lower()
    src_low = (getattr(entry, 'source', '') or '').strip().lower()
    if name_low.startswith('deck library') or '/deck-library-' in src_low or '/decklibrary' in src_low:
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
    return {
        'id': entry.id,
        'name': entry.name,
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


class BridgeState:
    def __init__(self, store: Store, repo_root: pathlib.Path, demo: bool = False):
        self.store = store
        self.repo_root = repo_root
        self.demo = demo
        self.lock = threading.RLock()
        self.profiles_path = store.root / 'ui-profiles.json'
        self.receiver = None
        self.pairing_code = ''
        self.catalog_cache = _load_catalog(repo_root, store)
        self.catalog_by_repo = {c['repository'].lower(): c for c in self.catalog_cache}
        self.switch2_emulators = _load_switch2_emulators(repo_root)
        self.demo_items = [dict(x) for x in DEMO_LIBRARY]
        self.jobs: dict[str, dict] = {}
        self.transfer_state: dict = {'active': False, 'done': 0, 'total': 0, 'last_received': ''}
        self.updates_cache: dict = {}
        self._load_cached_updates()
        self._autostart_deckstop_receiver()

    def _on_transfer_progress(self, done: int, total: int):
        with self.lock:
            self.transfer_state = {'active': done < total, 'done': int(done), 'total': int(total), 'last_received': self.transfer_state.get('last_received', '')}

    def _on_transfer_completed(self, entry):
        with self.lock:
            name = getattr(entry, 'name', '') or 'Transferencia recibida'
            self.transfer_state = {'active': False, 'done': 0, 'total': 0, 'last_received': name}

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
                completed=self._on_transfer_completed,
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
            })
        return formatted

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
            for rec in ports.installed(self.store):
                if isinstance(rec, dict) and rec.get('repository'):
                    repos.add(str(rec['repository']).lower())
        except Exception:
            pass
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
                'name': p.get('name') or p['id'],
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

        return {
            'id': entry.id,
            'name': entry.name,
            'adapter': adapter,
            'source': src,
            'cwd': getattr(entry, 'cwd', '') or '',
            'applied_preset_id': applied_id,
            'can_restore': can_restore,
            'presets': preset_rows,
            'diagnostics': diagnostics,
        }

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

    def install_port(self, repository: str) -> dict:
        repo_key = repository.strip().lower()
        item = self.catalog_by_repo.get(repo_key) or {'name': repository.strip(), 'repository': repository.strip()}
        with self.lock:
            existing_job = self.jobs.get(repo_key)
            if existing_job and existing_job.get('status') == 'running':
                return existing_job
            job = {
                'repository': item['repository'],
                'name': item.get('game_title') or item['name'],
                'status': 'running',
                'message': 'Descargando última versión…',
                'game_id': '',
                'started_at': time.time(),
            }
            self.jobs[repo_key] = job

        def work():
            try:
                def progress(msg):
                    with self.lock:
                        self.jobs[repo_key]['message'] = str(msg)[:180]
                install_root = ports.ports_root()
                record = ports.install(item, self.store, install_root, progress)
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
                try:
                    from . import updates
                    if isinstance(record, dict) and record.get('tag'):
                        updates.port_completed(self.store, item['repository'], record['tag'])
                        self._load_cached_updates()
                except Exception:
                    pass
                with self.lock:
                    self.jobs[repo_key]['status'] = 'done'
                    self.jobs[repo_key]['game_id'] = first_id
                    self.jobs[repo_key]['message'] = 'Instalado y agregado a tu biblioteca.'
            except Exception as exc:
                with self.lock:
                    self.jobs[repo_key]['status'] = 'error'
                    self.jobs[repo_key]['message'] = str(exc)[:220]

        threading.Thread(target=work, daemon=True).start()
        return job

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
                return w < 220 or (w / h) > 1.25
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
            needs = (not cur) or (fix_aspect and is_bad_aspect(cur))
            if not needs:
                continue
            repo = str((e.metadata or {}).get('port_repository') or '').lower()
            if repo and repo in self.catalog_by_repo:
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
                if rows:
                    local_path = cover_provider.download(rows[0], self.store)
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
        return {'count': len(items), 'items': items}

    def set_ui_mode(self, mode: str, relaunch: bool = True) -> dict:
        clean_mode = 'legacy' if str(mode).strip().lower() in ('legacy', 'gtk', 'classic') else 'modern'
        cfg = load_app_settings(self.store)
        cfg['ui_mode'] = clean_mode
        save_app_settings(cfg, self.store)
        if relaunch:
            installed = pathlib.Path.home() / 'Applications/DeckLibrary/launch.sh'
            launcher = installed if installed.is_file() else self.repo_root / 'launch.sh'
            env = dict(os.environ)
            env['DECK_LIBRARY_UI_MODE'] = clean_mode
            if clean_mode == 'legacy':
                env['DECK_LIBRARY_GTK'] = '1'
                if env.get('DISPLAY'):
                    env.setdefault('GDK_BACKEND', 'x11')
            else:
                env.pop('DECK_LIBRARY_GTK', None)
            subprocess.Popen([str(launcher)], env=env, start_new_session=True)
        return {'ui_mode': clean_mode, 'relaunched': bool(relaunch)}

    def open_classic_gtk(self) -> dict:
        return self.set_ui_mode('legacy', relaunch=True)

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
            'online': bool(peer or self.demo),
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
                        completed=self._on_transfer_completed,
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


def serve(store: Store | None = None, port: int = 0, demo: bool = False, static_dir: str | None = None) -> int:
    store = store or Store()
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    static_root = pathlib.Path(static_dir).resolve() if static_dir else None
    token = secrets.token_urlsafe(24)
    state = BridgeState(store, repo_root, demo=demo)

    debug_requests = os.environ.get('DECK_LIBRARY_BRIDGE_DEBUG') == '1'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if debug_requests:
                sys.stderr.write(f'[bridge] {fmt % args}\n')
                sys.stderr.flush()
            return

        def _send(self, code: int, payload: object):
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
                    if not str(target).startswith(str(static_root)) or not target.is_file():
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
                with state.lock:
                    self._send(200, {'jobs': list(state.jobs.values())})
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
            if parsed.path == '/api/updates/notes':
                repo = (qs.get('repo', [''])[0] or '').strip()
                tag = (qs.get('tag', [''])[0] or '').strip()
                self._send(200, state.update_notes(repo, tag))
                return
            if parsed.path == '/api/catalog':
                q = (qs.get('q', [''])[0] or '').strip().lower()
                plat = (qs.get('platform', [''])[0] or '').strip()
                installed_repos = state._installed_port_repos()
                items = state.catalog_cache
                if plat and plat != 'All':
                    items = [x for x in items if (x.get('platform') or '').lower() == plat.lower()]
                if q:
                    items = [
                        x for x in items
                        if q in (x.get('name') or '').lower()
                        or q in (x.get('game_title') or '').lower()
                        or q in (x.get('repository') or '').lower()
                        or q in (x.get('note') or '').lower()
                    ]
                enriched = [
                    {
                        **x,
                        'installed': x['repository'].lower() in installed_repos,
                        'cover_path': _cached_port_icon(store, x),
                    }
                    for x in items[:250]
                ]
                platforms = sorted({x.get('platform') or 'PC' for x in state.catalog_cache})
                self._send(200, {'total': len(items), 'platforms': platforms, 'items': enriched})
                return
            if parsed.path == '/api/port-art':
                repo = (qs.get('repo', [''])[0] or '').strip().lower()
                item = state.catalog_by_repo.get(repo)
                if not item:
                    self._send(404, {'error': 'Not found'})
                    return
                art_path = _cached_port_icon(store, item) or _fetch_port_icon(store, item)
                if not art_path or not pathlib.Path(art_path).is_file():
                    self._send(404, {'error': 'No cover'})
                    return
                p = pathlib.Path(art_path)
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
                if not p.is_file():
                    self._send(404, {'error': 'Not found'})
                    return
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
                        raise ValueError('Ingresá la ruta local de la carpeta o ZIP con tus BIOS.')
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
                    self._send(200, state.install_port(str(body.get('repository', ''))))
                    return
                if parsed.path == '/api/updates/check':
                    self._send(200, state.check_updates_now())
                    return
                if parsed.path == '/api/open-classic':
                    self._send(200, state.open_classic_gtk())
                    return
                if parsed.path == '/api/ui-mode':
                    self._send(200, state.set_ui_mode(str(body.get('mode', 'legacy')), bool(body.get('relaunch', True))))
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
                self._send(404, {'error': 'Not found'})
            except KeyError:
                self._send(404, {'error': 'Not found'})
            except ValueError as exc:
                self._send(400, {'error': str(exc)})
            except Exception as exc:
                self._send(500, {'error': str(exc)})

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    actual_port = server.server_address[1]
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
