export interface GameItem {
  id: string;
  name: string;
  platform: string;
  kind: string;
  favorite: boolean;
  version: string;
  size_gb?: number;
  fps: string;
  badge: string;
  profile: 'balanced' | 'performance' | 'quality' | 'compatibility';
  synced: boolean;
  in_steam: boolean;
  verified: boolean;
  tags: string[];
  repository: string;
  cover_url?: string;
  cover_path?: string;
  accent?: string;
  note: string;
}

export interface CatalogPort {
  name: string;
  game_title?: string;
  repository: string;
  folder?: string;
  platform: string;
  list?: string;
  icon?: string;
  cover_path?: string;
  note?: string;
  description?: string;
  supported_os?: string[];
  source?: string;
  installed?: boolean;
}

export interface UpdateItem {
  id: string;
  kind: 'app' | 'port' | 'catalog' | 'wii' | string;
  name: string;
  label: string;
  installed: string;
  latest: string;
  repository: string;
  page: string;
  notes: string;
  cover_path?: string;
  can_update?: boolean;
}

export interface PortJob {
  repository: string;
  name: string;
  status: 'running' | 'done' | 'error';
  message: string;
}

export interface Switch2Emulator {
  name: string;
  url: string;
  systems: string[];
  note: string;
  note_en?: string;
}

export interface Preferences {
  language: 'es' | 'en';
  theme: 'dark' | 'light';
  animations: boolean;
  sounds: boolean;
  sound_volume: number;
  ui_scale: number;
}

export interface SyncStatus {
  online: boolean;
  paired: boolean;
  peer_name: string;
  endpoint: string;
  pairing_code: string;
  error?: string;
}

export interface AppState {
  version: string;
  demo: boolean;
  library: GameItem[];
  recent_ids?: string[];
  preferences: Preferences;
  sync: SyncStatus;
  switch2_emulators: { emulators: Switch2Emulator[] };
  updates_count: number;
  updates_items?: UpdateItem[];
  catalog_count: number;
  switch2_ports_count: number;
  battery_percent?: number | null;
  charging?: boolean;
}

export interface SystemStatus {
  battery_percent: number | null;
  charging: boolean;
  steam_deck: boolean;
  os: string;
}

type BridgeInfo = { port: number; token: string; version: string };

let bridge: BridgeInfo | null = null;

declare global {
  interface Window {
    __TAURI_INTERNALS__?: unknown;
  }
}

async function tauriInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  if (!window.__TAURI_INTERNALS__) return null;
  try {
    const { invoke } = await import('@tauri-apps/api/core');
    return await invoke<T>(cmd, args);
  } catch {
    return null;
  }
}

export async function initBridge(): Promise<BridgeInfo | null> {
  if (bridge) return bridge;
  const qs = new URLSearchParams(window.location.search);
  const qPort = Number(qs.get('port'));
  const qToken = qs.get('token');
  if (qPort > 0 && qToken) {
    bridge = { port: qPort, token: qToken, version: '2.0.0' };
    return bridge;
  }
  const fromTauri = await tauriInvoke<BridgeInfo | null>('bridge_info');
  if (fromTauri && fromTauri.port) {
    bridge = fromTauri;
    return bridge;
  }
  return null;
}

export async function getSystemStatus(): Promise<SystemStatus> {
  const native = await tauriInvoke<SystemStatus>('system_status');
  if (native) return native;
  return { battery_percent: 84, charging: false, steam_deck: true, os: 'linux' };
}

export async function openExternal(url: string): Promise<void> {
  const handled = await tauriInvoke<void>('open_external', { url });
  if (handled === null) {
    window.open(url, '_blank', 'noopener,noreferrer');
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T | null> {
  const b = await initBridge();
  if (!b) return null;
  try {
    const sep = path.includes('?') ? '&' : '?';
    const url = `http://127.0.0.1:${b.port}${path}${sep}token=${encodeURIComponent(b.token)}`;
    const method = (init?.method || 'GET').toUpperCase();
    const headers: Record<string, string> = {};
    if (method !== 'GET') {
      headers['Content-Type'] = 'application/json';
      headers['X-Deck-Token'] = b.token;
    }
    const res = await fetch(url, {
      ...init,
      headers: {
        ...headers,
        ...((init?.headers as Record<string, string>) || {}),
      },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export function artPathSrc(path?: string): string | undefined {
  if (path && bridge) {
    return `http://127.0.0.1:${bridge.port}/api/art?path=${encodeURIComponent(path)}&token=${encodeURIComponent(bridge.token)}`;
  }
  return undefined;
}

export function coverSrc(game: GameItem): string | undefined {
  if (game.cover_url) return game.cover_url;
  return artPathSrc(game.cover_path);
}

export function portCoverSrc(port: CatalogPort): string | undefined {
  if (port.cover_path) return artPathSrc(port.cover_path);
  if (bridge && port.repository) {
    return `http://127.0.0.1:${bridge.port}/api/port-art?repo=${encodeURIComponent(port.repository)}&token=${encodeURIComponent(bridge.token)}`;
  }
  if (port.icon) return port.icon;
  return undefined;
}

export async function fetchState(): Promise<AppState | null> {
  return request<AppState>('/api/state');
}

export async function fetchCatalog(platform = 'All', q = ''): Promise<{ total: number; platforms: string[]; items: CatalogPort[] } | null> {
  const qs = new URLSearchParams();
  if (platform && platform !== 'All') qs.set('platform', platform);
  if (q.trim()) qs.set('q', q.trim());
  return request(`/api/catalog?${qs.toString()}`);
}

export async function toggleFavorite(id: string) {
  return request<{ id: string; favorite: boolean }>(`/api/game/${encodeURIComponent(id)}/favorite`, { method: 'POST' });
}

export async function setProfile(id: string, profile: GameItem['profile']) {
  return request<{ id: string; profile: GameItem['profile']; applied?: boolean; preset_name?: string; note?: string }>(
    `/api/game/${encodeURIComponent(id)}/profile`,
    {
      method: 'POST',
      body: JSON.stringify({ profile }),
    }
  );
}

export async function addToSteam(id: string) {
  return request<{ state: string; in_steam: boolean; message?: string; error?: string }>(
    `/api/game/${encodeURIComponent(id)}/steam`,
    { method: 'POST' }
  );
}

export async function rescanLibrary() {
  return request<{ added: number; total: number; library: GameItem[] }>('/api/library/scan', { method: 'POST' });
}

export async function installPort(repository: string) {
  return request<PortJob>('/api/port/install', {
    method: 'POST',
    body: JSON.stringify({ repository }),
  });
}

export async function fetchJobs() {
  return request<{ jobs: PortJob[] }>('/api/jobs');
}

export async function checkUpdatesNow() {
  return request<{ count: number; items: UpdateItem[] }>('/api/updates/check', { method: 'POST' });
}

export async function openClassicGtk() {
  return request<{ opened: boolean }>('/api/open-classic', { method: 'POST' });
}

export async function launchGame(id: string) {
  return request<{ launched: boolean; demo: boolean; name: string }>(`/api/game/${encodeURIComponent(id)}/play`, {
    method: 'POST',
  });
}

export async function saveSettings(prefs: Partial<Preferences>) {
  return request<Preferences>('/api/settings', { method: 'POST', body: JSON.stringify(prefs) });
}

export async function startPairing() {
  return request<SyncStatus>('/api/sync/pair', { method: 'POST' });
}

export async function revokePairing() {
  return request<SyncStatus>('/api/sync/revoke', { method: 'POST' });
}
