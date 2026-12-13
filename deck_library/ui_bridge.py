"""Local loopback JSON bridge connecting the Rust/Tauri v2 UI to Deck Library's Python engine.

Runs strictly on 127.0.0.1 with an ephemeral port and per-session random bearer token.
Works on both SteamOS (Linux) and Windows preview environments.
"""
from __future__ import annotations

import json
import mimetypes
import os
import pathlib
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, ports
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
        'cover_url': 'https://cdn2.steamgriddb.com/grid/4c30d76574c0486f5f9dcbf240a76c2a.png',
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
        'id': 'demo-pokopia',
        'name': 'Pokémon Pokopia',
        'platform': 'Switch 2',
        'kind': 'port',
        'favorite': False,
        'version': 'v2.0.1a',
        'size_gb': 7.9,
        'fps': '60 FPS',
        'badge': 'SWITCH 2 · RECOMPIA',
        'profile': 'balanced',
        'synced': True,
        'in_steam': False,
        'verified': True,
        'tags': ['Vulkan', 'Steam Deck', 'FSR'],
        'repository': 'Dittobyte/Recompia',
        'accent': '#10b981',
        'note': 'Recompilación nativa Recompia con soporte directo para Linux y Steam Deck.',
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
        'note': 'Lanzador comunitario XSEmu para capas GDK de Xbox Series X|S usadas con GTA VI (gestión de carpetas, caché de shaders y partidas).',
    },
    {
        'id': 'demo-rayman2',
        'name': 'Rayman 2: Revolution',
        'platform': 'PlayStation 2',
        'kind': 'port',
        'favorite': False,
        'version': 'v1.0.0',
        'size_gb': 1.2,
        'fps': '60 FPS',
        'badge': 'PS2 · RE-REVOLUTION',
        'profile': 'quality',
        'synced': True,
        'in_steam': True,
        'verified': True,
        'tags': ['Nativo', '60 FPS', 'Deckstop Sync'],
        'repository': 'quiver/rayman-re-revolution',
        'accent': '#3b82f6',
        'note': 'Port nativo de Rayman 2: Revolution con guardado sincronizado con Deckstop.',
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
    }


def _load_prefs(store: Store) -> dict:
    prefs = _default_prefs()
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
    allowed = {'language', 'theme', 'animations', 'sounds', 'sound_volume', 'ui_scale'}
    for k, v in updates.items():
        if k in allowed:
            prefs[k] = v
    store.root.mkdir(parents=True, exist_ok=True)
    atomic_json(store.root / 'ui-prefs.json', prefs)
    return prefs


def _load_catalog(repo_root: pathlib.Path) -> list[dict]:
    """Merge BUILTIN + bundled catalog/ports.json cleanly without duplicates."""
    seen: dict[str, dict] = {}
    for raw in ports.BUILTIN:
        cleaned = ports.clean(raw, raw.get('category', ''), 'Deck Library')
        if cleaned:
            cleaned['platform'] = ports.platform_for(cleaned.get('list') or raw.get('category', '')) or cleaned.get('list') or 'PC'
            cleaned['game_title'] = raw.get('game_title') or cleaned.get('game_title') or cleaned['name']
            cleaned['supported_os'] = raw.get('supported_os') or cleaned.get('supported_os') or ['linux', 'windows']
            seen[cleaned['repository'].lower()] = cleaned

    catalog_file = repo_root / 'catalog' / 'ports.json'
    if catalog_file.is_file():
        try:
            doc = json.loads(catalog_file.read_text(encoding='utf-8'))
            for raw in doc.get('apps', []):
                cleaned = ports.clean(raw, raw.get('category', ''), 'Catálogo')
                if not cleaned:
                    continue
                key = cleaned['repository'].lower()
                if key in seen:
                    # Enrich builtin entry with icon/release info from catalog
                    if not seen[key].get('icon') and cleaned.get('icon'):
                        seen[key]['icon'] = cleaned['icon']
                    continue
                cleaned['platform'] = ports.platform_for(cleaned.get('list') or raw.get('category', '')) or cleaned.get('list') or 'PC'
                seen[key] = cleaned
        except (OSError, ValueError):
            pass

    items = list(seen.values())
    # Prioritize Switch 2 and Xbox Series at top for quick discovery, then alphabetical
    def sort_key(item: dict):
        plat = item.get('platform', '')
        rank = 0 if plat == 'Switch 2' else (1 if plat == 'Xbox Series' else 2)
        return (rank, (item.get('game_title') or item.get('name') or '').lower())

    items.sort(key=sort_key)
    return items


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


def _entry_to_ui(entry: Entry, favorites: set[str], profiles: dict) -> dict:
    meta = entry.metadata or {}
    return {
        'id': entry.id,
        'name': entry.name,
        'platform': entry.platform or 'Linux',
        'kind': entry.kind or 'game',
        'favorite': entry.id in favorites,
        'version': str(meta.get('version') or ''),
        'size_gb': meta.get('size_gb'),
        'fps': meta.get('fps') or '60 FPS',
        'badge': f'{(entry.platform or "LINUX").upper()} · {"PORT NATIVO" if entry.kind == "port" else "EMULADO"}',
        'profile': profiles.get(entry.id, 'balanced'),
        'synced': bool(meta.get('deckstop_source') or meta.get('synced')),
        'in_steam': bool(meta.get('steam_appid')),
        'verified': bool(meta.get('verified', True)),
        'tags': [t for t in [meta.get('adapter') or 'Vulkan', 'Steam Deck'] if t],
        'repository': meta.get('port_repository') or meta.get('repository') or '',
        'cover_path': _resolve_cover(entry),
        'note': meta.get('note') or '',
    }


class BridgeState:
    def __init__(self, store: Store, repo_root: pathlib.Path, demo: bool = False):
        self.store = store
        self.repo_root = repo_root
        self.demo = demo
        self.lock = threading.RLock()
        self.favorites_path = store.root / 'ui-favorites.json'
        self.profiles_path = store.root / 'ui-profiles.json'
        self.receiver = None
        self.pairing_code = ''
        self.catalog_cache = _load_catalog(repo_root)
        self.switch2_emulators = _load_switch2_emulators(repo_root)
        self.demo_items = [dict(x) for x in DEMO_LIBRARY]

    def _favorites(self) -> set[str]:
        if self.favorites_path.is_file():
            try:
                data = json.loads(self.favorites_path.read_text(encoding='utf-8'))
                if isinstance(data, list):
                    return {str(x) for x in data}
            except (OSError, ValueError):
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

    def library(self) -> list[dict]:
        entries = self.store.load()
        if entries and not self.demo:
            favs = self._favorites()
            profs = self._profiles()
            return [_entry_to_ui(e, favs, profs) for e in entries]
        return self.demo_items

    def toggle_favorite(self, game_id: str) -> dict:
        with self.lock:
            if self.demo or not self.store.load():
                for item in self.demo_items:
                    if item['id'] == game_id:
                        item['favorite'] = not item['favorite']
                        return {'id': game_id, 'favorite': item['favorite']}
                raise KeyError(game_id)
            favs = self._favorites()
            if game_id in favs:
                favs.remove(game_id)
                state = False
            else:
                favs.add(game_id)
                state = True
            self.store.root.mkdir(parents=True, exist_ok=True)
            atomic_json(self.favorites_path, sorted(favs))
            return {'id': game_id, 'favorite': state}

    def set_profile(self, game_id: str, profile: str) -> dict:
        if profile not in ('balanced', 'performance', 'quality', 'compatibility'):
            raise ValueError('Perfil no válido')
        with self.lock:
            if self.demo or not self.store.load():
                for item in self.demo_items:
                    if item['id'] == game_id:
                        item['profile'] = profile
                        return {'id': game_id, 'profile': profile}
                raise KeyError(game_id)
            profs = self._profiles()
            profs[game_id] = profile
            self.store.root.mkdir(parents=True, exist_ok=True)
            atomic_json(self.profiles_path, profs)
            return {'id': game_id, 'profile': profile}

    def sync_status(self) -> dict:
        peer_file = self.store.root / 'deckstop-link' / 'peer.json'
        peer = None
        if peer_file.is_file():
            try:
                peer = json.loads(peer_file.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                peer = None
        endpoint = getattr(self.receiver, 'endpoint', '') if self.receiver else ''
        return {
            'online': bool(peer or self.demo),
            'paired': bool(peer),
            'peer_name': (peer or {}).get('name') or ('Deckstop PC (LAN)' if self.demo else ''),
            'endpoint': endpoint or ('192.168.88.10:39240' if self.demo else ''),
            'pairing_code': self.pairing_code,
        }

    def start_pairing(self) -> dict:
        with self.lock:
            if self.demo:
                self.pairing_code = f'{secrets.randbelow(900000) + 100000}'
                return self.sync_status()
            try:
                from .lan_transfer import Receiver
                if self.receiver is None or self.receiver.closed.is_set():
                    self.receiver = Receiver(self.store, persistent=True).start()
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
        from .runtime import launch
        threading.Thread(target=launch, args=(entry, self.store), daemon=True).start()
        return {'launched': True, 'demo': False, 'name': entry.name}


def serve(store: Store | None = None, port: int = 0, demo: bool = False, static_dir: str | None = None) -> int:
    store = store or Store()
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    static_root = pathlib.Path(static_dir).resolve() if static_dir else None
    token = secrets.token_urlsafe(24)
    state = BridgeState(store, repo_root, demo=demo)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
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
                lib = state.library()
                bat = _read_battery()
                self._send(200, {
                    'version': __version__,
                    'demo': state.demo,
                    'library': lib,
                    'preferences': _load_prefs(store),
                    'sync': state.sync_status(),
                    'switch2_emulators': state.switch2_emulators,
                    'updates_count': 3 if state.demo else 0,
                    'catalog_count': len(state.catalog_cache),
                    'switch2_ports_count': sum(1 for c in state.catalog_cache if c.get('platform') == 'Switch 2'),
                    'battery_percent': bat['battery_percent'],
                    'charging': bat['charging'],
                })
                return
            if parsed.path == '/api/catalog':
                q = (qs.get('q', [''])[0] or '').strip().lower()
                plat = (qs.get('platform', [''])[0] or '').strip()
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
                platforms = sorted({x.get('platform') or 'PC' for x in state.catalog_cache})
                self._send(200, {'total': len(items), 'platforms': platforms, 'items': items[:250]})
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
            if not self._authorized():
                self._send(401, {'error': 'Unauthorized'})
                return
            length = int(self.headers.get('Content-Length', '0') or '0')
            body = json.loads(self.rfile.read(length).decode('utf-8')) if length > 0 else {}
            parsed = urlparse(self.path)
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
                parts = [p for p in parsed.path.split('/') if p]
                if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'game':
                    game_id, action = parts[2], parts[3]
                    if action == 'favorite':
                        self._send(200, state.toggle_favorite(game_id))
                        return
                    if action == 'profile':
                        self._send(200, state.set_profile(game_id, str(body.get('profile', 'balanced'))))
                        return
                    if action == 'play':
                        self._send(200, state.launch_game(game_id))
                        return
                self._send(404, {'error': 'Not found'})
            except KeyError:
                self._send(404, {'error': 'Game not found'})
            except ValueError as exc:
                self._send(400, {'error': str(exc)})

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
