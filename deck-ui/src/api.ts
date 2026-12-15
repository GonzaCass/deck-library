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
  missing_label?: string;
  missing_reason?: string;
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
  notes_full?: string;
  cover_path?: string;
  can_update?: boolean;
}

export interface PortDetailData extends CatalogPort {
  installed_tag?: string;
  installed_folder?: string;
  game_id?: string;
  requirements?: Array<{ ok: boolean | null; text: string }>;
}

export interface PortJob {
  repository: string;
  name: string;
  status: 'running' | 'done' | 'error';
  message: string;
  game_id?: string;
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
  sidebar_visible?: boolean;
  nav_layout?: 'sidebar' | 'topbar';
}

export interface SyncStatus {
  online: boolean;
  paired: boolean;
  peer_name: string;
  endpoint: string;
  pairing_code: string;
  received_folders?: string[];
  transfer?: { active: boolean; done: number; total: number; last_received?: string };
  error?: string;
}

export interface StorageVolume {
  id: string;
  label: string;
  kind: 'internal' | 'sd' | 'disk' | string;
  path: string;
  mount: string;
  total_bytes: number;
  used_bytes: number;
  free_bytes: number;
  reserve_bytes: number;
  usable_bytes: number;
  used_percent: number;
  low_space: boolean;
}

export interface MirrorCategory {
  id: string;
  label: string;
  description: string;
  enabled: boolean;
  os_policy: string;
  path: string;
  origin: string;
  exists: boolean;
  files: number;
  bytes: number;
  truncated: boolean;
  volume_id: string;
  volume_free_bytes: number;
}

export interface NativeEmulatorInfo {
  id: string;
  name: string;
  systems: string;
  os: string;
  installed: boolean;
  source: string;
  command: string;
  flatpak_id: string;
}

export interface EcosystemSummary {
  os: string;
  sync_root: string;
  decklibrary_root: string;
  emudeck: {
    installed: boolean;
    root: string;
    roms: string;
    bios: string;
    saves: string;
    storage: string;
    tools: string;
    texturepacks: string;
    hdpacks: string;
    esde_media: string;
    esde: string;
    esde_installed: boolean;
    esde_theme: string;
    launchers: string;
    apps: string;
  };
  esde: {
    installed: boolean;
    root: string;
    theme: string;
    gamelists_path: string;
    themes_path: string;
    collections_path: string;
    settings_path: string;
    media_path: string;
    gamelists_count: number;
    themes_count: number;
    collections_count: number;
    media_systems_count: number;
  };
  storage: StorageVolume[];
  emulators: NativeEmulatorInfo[];
  categories: MirrorCategory[];
  advanced_roots: Array<{ id: string; label: string; path: string }>;
  sync_prefs: {
    prefer_emudeck: boolean;
    conflict_policy: 'newer' | 'skip' | 'overwrite';
    easy_categories: string[];
    custom_routes: Record<string, string>;
  };
  bios_summary: { path: string; origin: string; files: number; bytes: number };
  saves_summary: { path: string; origin: string; files: number; bytes: number };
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
  storage?: StorageVolume[];
}

export interface GamePreset {
  id: string;
  name: string;
  objective: string;
  notes: string;
  instructions: string;
  automatic: boolean;
  status: string;
  changes_count: number;
  target_path: string;
  preview_error: string;
  applied: boolean;
}

export interface GameDetailData {
  id: string;
  name: string;
  adapter: string;
  source: string;
  cwd: string;
  applied_preset_id: string;
  can_restore: boolean;
  presets: GamePreset[];
  diagnostics: Array<{ ok: boolean; text: string }>;
}

export interface CoverCandidate {
  title: string;
  url: string;
  provider: string;
  page: string;
}

export interface HiddenGame {
  id: string;
  name: string;
  platform: string;
  kind: string;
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

async function requestJson<T>(path: string, init?: RequestInit): Promise<{ ok: boolean; data: T | null; error?: string }> {
  const b = await initBridge();
  if (!b) return { ok: false, data: null, error: 'Bridge no disponible' };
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
    const parsed = await res.json().catch(() => null);
    if (!res.ok) {
      return { ok: false, data: null, error: (parsed && typeof parsed.error === 'string' ? parsed.error : `Error ${res.status}`) };
    }
    return { ok: true, data: parsed as T };
  } catch (err) {
    return { ok: false, data: null, error: String(err) };
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T | null> {
  const res = await requestJson<T>(path, init);
  return res.ok ? res.data : null;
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
  const res = await request<{ ui_mode: string; relaunched: boolean }>('/api/ui-mode', {
    method: 'POST',
    body: JSON.stringify({ mode: 'legacy', relaunch: true }),
  });
  if (res?.relaunched) {
    window.setTimeout(() => {
      void tauriInvoke<void>('quit_app');
    }, 250);
  }
  return res;
}

export async function fetchGameDetail(id: string) {
  return request<GameDetailData>(`/api/game/${encodeURIComponent(id)}/detail`);
}

export async function applyGamePreset(id: string, presetId: string) {
  return requestJson<{ applied: boolean; preset_id: string; preset_name: string; changes: number; backup: string }>(
    `/api/game/${encodeURIComponent(id)}/preset`,
    { method: 'POST', body: JSON.stringify({ preset_id: presetId }) }
  );
}

export async function restoreGamePreset(id: string) {
  return requestJson<{ restored: boolean; backup: string }>(
    `/api/game/${encodeURIComponent(id)}/preset/restore`,
    { method: 'POST' }
  );
}

export async function searchGameCovers(id: string) {
  return requestJson<{ query: string; items: CoverCandidate[] }>(`/api/game/${encodeURIComponent(id)}/covers`);
}

export async function setGameCover(id: string, candidate: CoverCandidate) {
  return requestJson<{ id: string; cover_path: string }>(
    `/api/game/${encodeURIComponent(id)}/cover`,
    { method: 'POST', body: JSON.stringify(candidate) }
  );
}

export async function openGameFolder(id: string) {
  return requestJson<{ opened: boolean; folder: string }>(`/api/game/${encodeURIComponent(id)}/open-folder`, { method: 'POST' });
}

export async function setGameHidden(id: string, hidden: boolean) {
  return request<{ id: string; hidden: boolean; library: GameItem[] }>(
    `/api/game/${encodeURIComponent(id)}/hide`,
    { method: 'POST', body: JSON.stringify({ hidden }) }
  );
}

export async function fetchHiddenGames() {
  return request<{ items: HiddenGame[] }>('/api/hidden');
}

export async function fetchPortDetail(repo: string) {
  return request<PortDetailData>(`/api/port/detail?repo=${encodeURIComponent(repo)}`);
}

export async function fetchUpdateNotes(repo: string, tag = '') {
  const qs = new URLSearchParams({ repo });
  if (tag) qs.set('tag', tag);
  return request<{ repository: string; name: string; installed: string; latest: string; page: string; notes_full: string }>(
    `/api/updates/notes?${qs.toString()}`
  );
}

export async function fetchMissingCovers(fixAspect = false) {
  return request<{ updated: number; still_missing: number; library: GameItem[] }>('/api/library/fetch-covers', {
    method: 'POST',
    body: JSON.stringify({ fix_aspect: fixAspect }),
  });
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

export async function fetchEcosystem() {
  return request<EcosystemSummary>('/api/ecosystem');
}

export async function rescanEcosystem() {
  return request<EcosystemSummary>('/api/ecosystem/rescan', { method: 'POST' });
}

export async function saveSyncPrefs(patch: Partial<EcosystemSummary['sync_prefs']>) {
  return requestJson<EcosystemSummary>('/api/sync/prefs', {
    method: 'POST',
    body: JSON.stringify(patch),
  });
}

export async function openSyncFolder(opts: { path?: string; category?: string }) {
  return requestJson<{ ok: boolean; path: string }>('/api/sync/open-folder', {
    method: 'POST',
    body: JSON.stringify(opts),
  });
}

export async function importLocalBios(source: string) {
  return requestJson<{ ok: boolean; destination: string; origin: string; copied: number; skipped: number; skipped_os: number; bytes: number }>(
    '/api/bios/import',
    { method: 'POST', body: JSON.stringify({ source }) }
  );
}
