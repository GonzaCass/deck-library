export interface GameItem {
  id: string;
  name: string;
  /** The game a port plays, when its own name does not say it. */
  game_title?: string;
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
  date?: number;
  availability?: PortAvailability | null;
}

/** Why the latest release of a port cannot be installed, and what can be done instead. */
export interface PortAvailability {
  status: 'web' | 'moved' | 'build' | 'earlier' | 'installer' | 'systems' | 'files' | 'source' | 'windows-source' | 'unfinished' | 'study' | 'paused' | 'retired' | 'none' | 'gone';
  /** The latest version, and the earlier one that can be installed. */
  tag?: string;
  use?: string;
  url?: string;
  systems?: string[];
  alternative?: { repository: string; name: string };
}

export interface UpdateItem {
  /** The tool that installs it, when it is not a port of the catalogue. */
  tool?: string;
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
  /** The last attempt at this version did not finish. */
  failed?: boolean;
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
  status: 'running' | 'done' | 'needs_files' | 'cancelled' | 'error';
  message: string;
  game_id?: string;
  kind?: 'install' | 'update' | 'prepare' | 'tool';
  /** The version of the port the person chose, when it is not the latest. */
  version?: string;
  /** Known only while the current step reports it. */
  percent?: number | null;
  elapsed?: number;
  /** Whether the player has already seen how it ended. */
  seen?: boolean;
  /** What went wrong, in the words of the step that failed. */
  reason?: string;
  /** The number of the report already sent for this failure. */
  reported?: string;
  /** The project has nothing to install: not a failure of the app. */
  no_report?: boolean;
  /** Seconds since the start, and the line. */
  log?: Array<[number, string]>;
}

/** What would be sent about a task that failed, or sending it to the project. */
export function reportJob(repository: string, send: boolean) {
  return requestJson<{ content?: string; id?: string; followed?: boolean }>('/api/job/report', { method: 'POST', body: JSON.stringify({ repository, send }) });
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
  start_page?: 'home' | 'library' | 'ports';
  buttons?: 'xbox' | 'playstation' | 'nintendo';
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
  native_ports?: NativePort[];
  /** The last launch ended by itself with an error. Closing the game does not count. */
  last_crash?: GameCrash | null;
}

export interface GameCrash {
  seconds: number;
  at: number;
  /** The number of the report already sent for it. */
  reported: string;
}

/** A port of the same game and console as an emulated entry. */
export interface NativePort {
  repository: string;
  name: string;
  title: string;
  installed: boolean;
  working: boolean;
  game_id: string;
}

export interface PortFile {
  path: string;
  name: string;
  where: string;
  match: boolean;
  exact: boolean;
  size_gb: number;
}

export interface PortSetup {
  repository: string;
  state: 'not_installed' | 'missing' | 'needs_files' | 'needs_prepare' | 'asks' | 'ready';
  needs: Array<{ key: string; label: string; ok: boolean | null; text: string }>;
  candidates: PortFile[];
  extensions: string[];
  folder: string;
  help: string;
  note?: string;
  convert: boolean;
  key: string;
  game_id: string;
}

export interface FolderListing {
  path: string;
  parent: string;
  places: Array<{ name: string; path: string }>;
  folders: Array<{ name: string; path: string }>;
  files: Array<{ name: string; path: string; size_gb: number }>;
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
  return { battery_percent: null, charging: false, steam_deck: true, os: 'linux' };
}

/** Tell the window that the interface is alive, so it keeps drawing with the graphics card. */
export async function windowReady(): Promise<void> {
  await tauriInvoke<void>('window_ready');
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

/** Lists ask for the small copy of a cover; a game's own page shows the original. */
export function artPathSrc(path?: string, size: 'small' | 'full' = 'small'): string | undefined {
  if (path && bridge) {
    return `http://127.0.0.1:${bridge.port}/api/art?path=${encodeURIComponent(path)}${size === 'small' ? '&size=small' : ''}&token=${encodeURIComponent(bridge.token)}`;
  }
  return undefined;
}

export function coverSrc(game: GameItem, size: 'small' | 'full' = 'small'): string | undefined {
  if (game.cover_url) return game.cover_url;
  return artPathSrc(game.cover_path, size);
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

export type CatalogQuery = { platform?: string; q?: string; show?: 'installed' | 'installable' | ''; sort?: 'new' | 'name' | ''; offset?: number; limit?: number };
export type CatalogPage = { total: number; platforms: string[]; platform_counts: Record<string, number>; installed_count: number; items: CatalogPort[] };

export async function fetchCatalog(query: CatalogQuery): Promise<CatalogPage | null> {
  const qs = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value && value !== 'All') qs.set(key, String(value).trim());
  });
  return request(`/api/catalog?${qs.toString()}`);
}

/** Ask the project again: it may have published a package since. */
export async function checkPortAvailability(repo: string) {
  return request<{ availability: PortAvailability | null }>(`/api/port/availability?repo=${encodeURIComponent(repo)}`);
}

export async function fetchPortSetup(repo: string) {
  return request<PortSetup>(`/api/port/setup?repo=${encodeURIComponent(repo)}`);
}

/** Give an installed port one of the player's files; an empty path only prepares it again. */
export async function usePortFile(repository: string, path: string) {
  return requestJson<PortJob>('/api/port/use', { method: 'POST', body: JSON.stringify({ repository, path }) });
}

export async function cancelPort(repository: string) {
  return request<{ cancelled: boolean }>('/api/port/cancel', { method: 'POST', body: JSON.stringify({ repository }) });
}

export async function browseFiles(path: string, extensions: string[], hidden = false) {
  const qs = new URLSearchParams({ path, ext: extensions.join(','), hidden: hidden ? '1' : '' });
  return requestJson<FolderListing>(`/api/files?${qs.toString()}`);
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

export async function installPort(repository: string, game = '', version = '') {
  return requestJson<PortJob>('/api/port/install', {
    method: 'POST',
    body: JSON.stringify({ repository, game, version }),
  });
}

export async function fetchJobs() {
  return request<{ jobs: PortJob[] }>('/api/jobs');
}

export async function fetchJob(repository: string) {
  return request<PortJob>(`/api/job?repository=${encodeURIComponent(repository)}`);
}

export async function markJobSeen(repository: string) {
  return request<{ seen: boolean }>('/api/job/seen', { method: 'POST', body: JSON.stringify({ repository }) });
}

/** Ask SteamOS to play an interface sound. Null when there is no bridge; false when the system has no player. */
export async function playSystemSound(name: string, volume: number): Promise<boolean | null> {
  const res = await request<{ played: boolean }>('/api/sound', { method: 'POST', body: JSON.stringify({ name, volume }) });
  return res ? res.played : null;
}

export async function checkUpdatesNow() {
  return request<{ count: number; items: UpdateItem[]; errors?: string[]; incomplete?: boolean; rate_limited?: boolean }>('/api/updates/check', { method: 'POST' });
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

export type LocateInfo = { supported: boolean; problem: string; candidates: string[] };

export async function fetchLocateInfo(id: string) {
  return request<LocateInfo>(`/api/game/${encodeURIComponent(id)}/locate`);
}

export async function locateGame(id: string, path: string) {
  return requestJson<{ id: string; located: boolean; library: GameItem[] }>(
    `/api/game/${encodeURIComponent(id)}/locate`,
    { method: 'POST', body: JSON.stringify({ path }) }
  );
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

export async function fetchSyncStatus() {
  return request<SyncStatus>('/api/sync/status');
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

// --- Requests and account ---------------------------------------------------------------------

export interface RequestRow {
  id: string; title: string; state: string; category: string; platform: string; note?: string; details?: string; repository?: string;
  login?: string; report_id?: string; unread?: boolean; updated?: number | string; replies?: Array<{ state: string; note: string }>;
}
export interface CommunityOverview {
  account: { login: string; admin: boolean };
  platforms: Array<{ id: string; label: string }>;
  categories: Array<{ id: string; label: string }>;
  states: Array<{ id: string; label: string }>;
  mine: RequestRow[]; unread: number; inbox: RequestRow[]; pending: number; error: string;
}
export const fetchCommunity = () => request<CommunityOverview>('/api/community');
export function community<T>(action: string, body: object = {}) {
  return requestJson<T>(`/api/community/${action}`, { method: 'POST', body: JSON.stringify(body) });
}

// --- Tools: every function that needs a form ------------------------------------------------------

export type FormValue = string | number | boolean | string[];
export interface ToolAction { id: string; label: string; tone?: string; job?: boolean; confirm?: string; disabled?: boolean }
export interface ToolCard { id: string; scope: string; group: string; label: string; text: string; tone: string }
export interface ToolField {
  type: string; key?: string; label?: string; value?: FormValue; hint?: string; text?: string; tone?: string; content?: string; copy?: boolean; url?: string;
  options?: Array<{ id: string; label: string; note?: string; icon?: string }>; refresh?: boolean; extensions?: string[]; min?: number; max?: number; step?: number | 'any';
  rows?: Array<{ title: string; note: string; detail: string; ok: boolean | null; icon?: string | null; actions: ToolAction[] }>;
  images?: Array<{ id: string; thumb: string; label: string }>;
}
export interface ToolForm extends ToolCard { target: string; intro: string; fields: ToolField[]; actions: ToolAction[] }
export interface ToolResult {
  job: PortJob | null; message: string; close?: boolean; gone?: boolean; open_game?: string; open_port?: string; values?: Record<string, FormValue>;
  sites?: Array<{ port: number; name: string; url: string }>;
  notes?: { title: string; text: string };
}
export function fetchTools(scope: string, id = '') {
  return request<{ tools: ToolCard[] }>(`/api/tools?${new URLSearchParams({ scope, id }).toString()}`);
}
export function openToolForm(tool: string, target: string, values?: Record<string, FormValue>) {
  return requestJson<ToolForm>('/api/tool/form', { method: 'POST', body: JSON.stringify({ tool, target, values }) });
}
export function runTool(tool: string, target: string, action: string, values: Record<string, FormValue>, job: boolean) {
  return requestJson<ToolResult>('/api/tool/run', { method: 'POST', body: JSON.stringify({ tool, target, action, values, job }) });
}
