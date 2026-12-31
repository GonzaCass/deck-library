import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeftRight,
  ArrowRight,
  BatteryCharging,
  BatteryMedium,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  Compass,
  Cpu,
  Download,
  ExternalLink,
  Gamepad2,
  HardDrive,
  Home,
  Image,
  Layers,
  Leaf,
  Library,
  PanelLeftClose,
  PanelLeftOpen,
  MessageSquare,
  Monitor,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Star,
  Bug,
  TriangleAlert,
  Volume2,
  VolumeX,
  Wifi,
  Wrench,
  X,
  Zap,
} from 'lucide-react';
import {
  type AppState,
  type CommunityOverview,
  type ToolResult,
  type CatalogPort,
  type CoverCandidate,
  type EcosystemSummary,
  type GameCrash,
  type GameDetailData,
  type GameItem,
  type GamePreset,
  type HiddenGame,
  type PortDetailData,
  type PortJob,
  type Preferences,
  type SystemStatus,
  type UpdateItem,
  addToSteam,
  applyGamePreset,
  artPathSrc,
  checkUpdatesNow,
  coverSrc,
  fetchCatalog,
  fetchCommunity,
  fetchEcosystem,
  fetchGameDetail,
  fetchHiddenGames,
  portCoverSrc,
  markJobSeen,
  fetchJobs,
  fetchMissingCovers,
  fetchPortDetail,
  fetchState,
  fetchUpdateNotes,
  getSystemStatus,
  installPort,
  launchGame,
  openExternal,
  openGameFolder,
  rescanLibrary,
  restoreGamePreset,
  saveSettings,
  searchGameCovers,
  setGameCover,
  setGameHidden,
  setProfile,
  toggleFavorite,
  windowReady,
} from './api';
import { sound } from './audio';
import { JobPill, JobWindow, ScreenOff } from './JobView';
import { ConsoleIcon, platformAccent } from './ConsoleBadge';
import {
  BiosSavesSection,
  EmuDeckSection,
  EmulatorsSection,
  formatBytes,
} from './EcosystemViews';
import { Ps5Section } from './Ps5View';
import { SyncSection } from './SyncView';
import { type DeckAction, useDeckControls } from './gamepad';
import { focusContent, focusFirst, moveFocus, scrollText } from './focus';
import { changePage, fadeClosedDialogs, placeGlider, showRing } from './motion';
import { Changelog } from './Changelog';
import { L, STRINGS, setLang } from './i18n';
import { AmbientCover, ConsolePicker, CoverGraphic, LocatePanel, PortCoverThumb } from './parts';
import { RequestsSection } from './RequestsView';
import { GameSections, SectionDialog, type SectionId, useGameTools } from './GameSections';
import { type OpenTool, ToolDialog, ToolList } from './ToolViews';
import { NativePortPanel, PortCard, PortPage, PortsSection, type PortTab } from './PortViews';

type TabId = 'home' | 'library' | 'ports' | 'updates' | 'sync' | 'ps5' | 'requests' | 'settings' | 'emulators' | 'emudeck' | 'bios' | 'tools';
type LibraryKindFilter = 'all' | 'ports' | 'emulators' | 'favorites';
/** The sections of the sidebar. The rest are advanced pages opened from Settings. */
const TABS: TabId[] = ['home', 'library', 'ports', 'updates', 'sync', 'ps5', 'requests', 'settings'];
const ADVANCED: TabId[] = ['emulators', 'emudeck', 'bios', 'tools'];

const EMPTY_STATE: AppState = {
  version: '',
  demo: false,
  updates_count: 0,
  updates_items: [],
  catalog_count: 0,
  switch2_ports_count: 0,
  recent_ids: [],
  preferences: {
    language: 'es',
    theme: 'dark',
    animations: true,
    sounds: true,
    sound_volume: 0.65,
    ui_scale: 1,
  },
  sync: {
    online: false,
    paired: false,
    peer_name: '',
    endpoint: '',
    pairing_code: '',
  },
  switch2_emulators: { emulators: [] },
  library: [],
};

export default function App() {
  const [state, setState] = useState<AppState>(EMPTY_STATE);
  const [loading, setLoading] = useState(true);
  const [bridgeOffline, setBridgeOffline] = useState(false);
  const [sys, setSys] = useState<SystemStatus>({ battery_percent: null, charging: false, steam_deck: true, os: 'linux' });
  const [tab, setTab] = useState<TabId>('home');
  const [selectedGameId, setSelectedGameId] = useState<string | null>(null);
  const [platformFilter, setPlatformFilter] = useState<string>('All');
  const [kindFilter, setKindFilter] = useState<LibraryKindFilter>('all');
  const [portFilter, setPortFilter] = useState<string>('All');
  const [portTab, setPortTab] = useState<PortTab>('new');
  const [portVersion, setPortVersion] = useState(0);
  const [newPorts, setNewPorts] = useState<CatalogPort[]>([]);
  const [foundPorts, setFoundPorts] = useState<CatalogPort[]>([]);
  const [search, setSearch] = useState('');
  const [jobs, setJobs] = useState<Record<string, PortJob>>({});
  const [scanning, setScanning] = useState(false);
  const [checkingUpdates, setCheckingUpdates] = useState(false);
  const [detail, setDetail] = useState<GameDetailData | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [applyingPresetId, setApplyingPresetId] = useState<string | null>(null);
  const [coverPickerOpen, setCoverPickerOpen] = useState(false);
  const [coverCandidates, setCoverCandidates] = useState<CoverCandidate[]>([]);
  const [coverSearching, setCoverSearching] = useState(false);
  const [hiddenGames, setHiddenGames] = useState<HiddenGame[]>([]);
  const [selectedPort, setSelectedPort] = useState<PortDetailData | null>(null);
  const [selectedUpdate, setSelectedUpdate] = useState<UpdateItem | null>(null);
  const [updateChangelog, setUpdateChangelog] = useState<string>('');
  const [changelogLoading, setChangelogLoading] = useState(false);
  const [autofillingCovers, setAutofillingCovers] = useState(false);
  const [ecosystem, setEcosystem] = useState<EcosystemSummary | null>(null);
  const [clock, setClock] = useState(() =>
    new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  );
  const [toast, setToast] = useState<string>('');
  const [requests, setRequests] = useState<CommunityOverview | null>(null);
  const [requestStart, setRequestStart] = useState<{ game: GameItem | null; view?: 'new' | 'report'; crash?: GameCrash; key: number }>({ game: null, key: 0 });
  const [openTool, setOpenTool] = useState<OpenTool | null>(null);
  const [toolVersion, setToolVersion] = useState(0);
  const [gameSection, setGameSection] = useState<SectionId | null>(null);
  const gameTools = useGameTools(selectedGameId, toolVersion);
  /** The task whose window is open. */
  const [openJob, setOpenJob] = useState('');
  const [screenOff, setScreenOff] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const toastTimer = useRef<number | null>(null);

  const prefs = state.preferences;
  const t = STRINGS[prefs.language || 'es'];
  setLang(prefs.language || 'es');

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(''), Math.min(8000, 2400 + msg.length * 40));
  }, []);

  useEffect(() => {
    sound.enabled = prefs.sounds;
    sound.volume = prefs.sound_volume;
  }, [prefs.sounds, prefs.sound_volume]);

  useEffect(() => {
    const id = window.setInterval(() => {
      setClock(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }));
    }, 15000);
    return () => window.clearInterval(id);
  }, []);

  const loadLiveState = useCallback(async () => {
    setLoading(true);
    setBridgeOffline(false);
    const [liveState, liveSys] = await Promise.all([fetchState(), getSystemStatus()]);
    if (liveState) {
      setState(liveState);
      if (typeof liveState.battery_percent === 'number') {
        setSys((prev) => ({
          ...prev,
          battery_percent: liveState.battery_percent ?? prev.battery_percent,
          charging: Boolean(liveState.charging),
        }));
      } else {
        setSys(liveSys);
      }
    } else {
      setSys(liveSys);
      setBridgeOffline(true);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void loadLiveState();
  }, [loadLiveState]);

  // A little after the first drawing: a graphics failure would have closed the page by then.
  useEffect(() => {
    const id = window.setTimeout(() => void windowReady(), 1500);
    return () => window.clearTimeout(id);
  }, []);

  // Open on the section chosen in Settings, once.
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current || loading || bridgeOffline) return;
    opened.current = true;
    if (prefs.start_page && prefs.start_page !== 'home') setTab(prefs.start_page);
  }, [bridgeOffline, loading, prefs.start_page]);

  useEffect(() => {
    document.documentElement.style.fontSize = `${Math.round(16 * Math.min(1.3, Math.max(1, Number(prefs.ui_scale) || 1)))}px`;
  }, [prefs.ui_scale]);

  // At once: how a task ended that nobody has seen. A moment later: updates chosen as automatic, which start on their own.
  useEffect(() => {
    if (loading) return;
    const read = async () => {
      const res = await fetchJobs();
      if (res?.jobs.length) setJobs((prev) => ({ ...Object.fromEntries(res.jobs.map((j) => [j.repository.toLowerCase(), j])), ...prev }));
    };
    void read();
    const id = window.setTimeout(() => void read(), 8000);
    return () => window.clearTimeout(id);
  }, [loading]);

  const loadRequests = useCallback(async () => {
    const next = await fetchCommunity();
    if (next) setRequests(next);
  }, []);
  const waiting = requests ? requests.unread + requests.pending : 0;
  const known = useRef<number | null>(null);
  useEffect(() => {
    void loadRequests();
    const id = window.setInterval(() => void loadRequests(), 120000);
    return () => window.clearInterval(id);
  }, [loadRequests]);
  useEffect(() => {
    if (!requests) return;
    if (waiting > (known.current ?? 0)) showToast(requests.account.admin && requests.pending ? L('Hay solicitudes para responder', 'There are requests to answer') : L('Hay una respuesta en Solicitudes', 'There is an answer in Requests'));
    known.current = waiting;
  }, [requests, showToast, waiting]);

  useEffect(() => {
    let active = true;
    void (async () => {
      const eco = await fetchEcosystem();
      if (active && eco) setEcosystem(eco);
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!['emudeck', 'emulators', 'sync', 'bios'].includes(tab)) return;
    let active = true;
    void (async () => {
      const eco = await fetchEcosystem();
      if (active && eco) setEcosystem(eco);
    })();
    return () => {
      active = false;
    };
  }, [tab]);

  useEffect(() => {
    let active = true;
    void fetchCatalog({ sort: 'new', limit: 6 }).then((res) => { if (active && res) setNewPorts(res.items); });
    return () => { active = false; };
  }, [portVersion]);

  // Searching from Home or My games also offers ports that are not installed yet.
  useEffect(() => {
    const q = search.trim();
    if (tab !== 'library' || q.length < 2) { setFoundPorts([]); return; }
    let active = true;
    const wait = window.setTimeout(() => {
      void fetchCatalog({ q, limit: 12 }).then((res) => { if (active && res) setFoundPorts(res.items.filter((p) => !p.installed).slice(0, 6)); });
    }, 200);
    return () => { active = false; window.clearTimeout(wait); };
  }, [search, tab, portVersion]);

  const filteredLibrary = useMemo(() => {
    const q = search.trim().toLowerCase();
    return state.library.filter((g) => {
      if (kindFilter === 'ports' && g.kind !== 'port' && g.kind !== 'wiicompiled') return false;
      if (kindFilter === 'emulators' && g.kind !== 'emulated') return false;
      if (kindFilter === 'favorites' && !g.favorite) return false;
      if (platformFilter !== 'All' && g.platform !== platformFilter) return false;
      if (q && !g.name.toLowerCase().includes(q) && !(g.game_title || '').toLowerCase().includes(q) && !g.platform.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [state.library, kindFilter, platformFilter, search]);

  const homeGames = useMemo(() => {
    const byId = new Map(state.library.map((g) => [g.id, g]));
    const picked: GameItem[] = [];
    const seen = new Set<string>();
    for (const id of state.recent_ids || []) {
      const item = byId.get(id);
      if (item && !seen.has(item.id)) {
        picked.push(item);
        seen.add(item.id);
      }
    }
    for (const item of state.library) {
      if (item.favorite && !seen.has(item.id)) {
        picked.push(item);
        seen.add(item.id);
      }
    }
    for (const item of state.library) {
      if (item.cover_path && !seen.has(item.id)) {
        picked.push(item);
        seen.add(item.id);
      }
    }
    for (const item of state.library) {
      if (!seen.has(item.id)) {
        picked.push(item);
        seen.add(item.id);
      }
    }
    return picked.slice(0, 10);
  }, [state.library, state.recent_ids]);

  const selectedGame = useMemo(
    () => state.library.find((g) => g.id === selectedGameId) || null,
    [state.library, selectedGameId]
  );

  const heroGame = selectedGame || homeGames[0];
  const ambientCover = selectedGame ? coverSrc(selectedGame) : tab === 'home' && heroGame ? coverSrc(heroGame) : undefined;
  const ambientColor = selectedGame
    ? platformAccent(selectedGame.platform, selectedGame.accent)
    : tab === 'home' && heroGame
      ? platformAccent(heroGame.platform, heroGame.accent)
      : '#3b82f6';

  /** The section the player is heading to, while the current page is still fading out. */
  const [heading, setHeading] = useState<TabId | null>(null);
  const place = useRef<TabId>(tab);
  place.current = heading ?? tab;
  const byKeys = useRef(false);
  const back = useRef({ game: '', top: 0 });
  const switchTab = useCallback((next: TabId) => {
    sound.tabWhoosh();
    const order = [...TABS, ...ADVANCED];
    const forward = order.indexOf(next) >= order.indexOf(place.current);
    place.current = next;
    setHeading(next);
    changePage(forward ? 'next' : 'prev', () => {
      back.current.game = '';
      setSelectedGameId(null);
      setTab(next);
      setHeading(null);
    }, () => {
      document.querySelector('.main-viewport')?.scrollTo(0, 0);
      if (byKeys.current) focusContent();
      byKeys.current = false;
    });
  }, []);

  const handlePlay = useCallback(
    async (game: GameItem) => {
      sound.launchFanfare();
      showToast(`${t.toastLaunched} ${game.name}…`);
      await launchGame(game.id);
    },
    [showToast, t.toastLaunched]
  );

  useEffect(() => {
    const running = Object.values(jobs).some((j) => j.status === 'running');
    if (!running) return;
    const id = window.setInterval(async () => {
      const res = await fetchJobs();
      if (!res) return;
      const map: Record<string, PortJob> = {};
      let finishedAny = false;
      let waiting: PortJob | null = null as PortJob | null;
      res.jobs.forEach((j) => {
        const key = j.repository.toLowerCase();
        map[key] = j;
        if (jobs[key]?.status === 'running' && j.status !== 'running') {
          finishedAny = true;
          if (j.status === 'error') sound.errorBuzz();
          else if (j.status !== 'cancelled') sound.doneChime();
          if (openJob !== key) showToast(`${j.name}: ${j.message}`);
          if (j.status === 'needs_files' && openJob !== key) waiting = j;
        }
      });
      setJobs(map);
      if (finishedAny) {
        const live = await fetchState();
        if (live) setState(live);
        setPortVersion((v) => v + 1);
        setToolVersion((v) => v + 1);
        if (selectedPort) {
          const freshPort = await fetchPortDetail(selectedPort.repository);
          if (freshPort) setSelectedPort(freshPort);
        } else if (waiting) {
          // Installed, but the player still has to choose the game: take them to that step.
          const port = await fetchPortDetail(waiting.repository);
          if (port) setSelectedPort(port);
        }
      }
    }, 1200);
    return () => window.clearInterval(id);
  }, [jobs, openJob, selectedPort, showToast]);

  const handleOpenPortDetail = useCallback(async (port: CatalogPort) => {
    sound.confirmChime();
    setSelectedPort(port);
    const full = await fetchPortDetail(port.repository);
    if (full) setSelectedPort(full);
  }, []);

  const handleOpenUpdateDetail = useCallback(async (item: UpdateItem) => {
    sound.confirmChime();
    setSelectedUpdate(item);
    setUpdateChangelog(item.notes_full || item.notes || '');
    if (!item.notes_full && item.repository) {
      setChangelogLoading(true);
      try {
        const res = await fetchUpdateNotes(item.repository, item.latest);
        if (res?.notes_full) setUpdateChangelog(res.notes_full);
      } finally {
        setChangelogLoading(false);
      }
    }
  }, []);

  const handleAutofillCovers = useCallback(
    async (fixAspect = false) => {
      sound.confirmChime();
      setAutofillingCovers(true);
      try {
        const res = await fetchMissingCovers(fixAspect);
        if (res) {
          setState((prev) => ({ ...prev, library: res.library }));
          showToast(
            res.updated > 0
              ? L(`${res.updated} carátulas descargadas.`, `${res.updated} covers downloaded.`)
              : L('No hay carátulas nuevas para descargar.', 'There are no new covers to download.')
          );
        }
      } finally {
        setAutofillingCovers(false);
      }
    },
    [showToast]
  );

  const handleProfile = useCallback(
    async (game: GameItem, profile: GameItem['profile']) => {
      sound.togglePop(true);
      setState((prev) => ({
        ...prev,
        library: prev.library.map((g) => (g.id === game.id ? { ...g, profile } : g)),
      }));
      const res = await setProfile(game.id, profile);
      const labelMap = {
        balanced: t.profileBalanced,
        performance: t.profilePerf,
        quality: t.profileQuality,
        compatibility: t.profileCompat,
      };
      if (res?.applied && res.preset_name) {
        showToast(`${t.toastProfile} ${res.preset_name}`);
      } else {
        showToast(`${t.toastProfile} ${labelMap[profile]}`);
      }
    },
    [showToast, t]
  );

  const handleAddToSteam = useCallback(
    async (game: GameItem) => {
      sound.confirmChime();
      const res = await addToSteam(game.id);
      if (res?.in_steam) {
        setState((prev) => ({
          ...prev,
          library: prev.library.map((g) => (g.id === game.id ? { ...g, in_steam: true } : g)),
        }));
        showToast(res.state === 'idle' ? t.inSteam : t.toastSteam);
      } else {
        sound.errorBuzz();
        showToast(res?.error || L('No se pudo agregar a Steam', 'Could not add to Steam'));
      }
    },
    [showToast, t.inSteam, t.toastSteam]
  );

  const setSync = useCallback((next: AppState['sync']) => setState((prev) => ({ ...prev, sync: next })), []);

  const handleRescan = useCallback(async () => {
    sound.confirmChime();
    setScanning(true);
    try {
      const res = await rescanLibrary();
      if (res) {
        setState((prev) => ({ ...prev, library: res.library }));
        showToast(res.added > 0 ? L(`${res.added} juegos nuevos (${res.total} en total)`, `${res.added} new games (${res.total} in total)`) : L('No se encontraron juegos nuevos', 'No new games found'));
      }
    } finally {
      setScanning(false);
    }
  }, [showToast]);

  /** A task the player started: its window opens with it. */
  const addJob = useCallback((job: PortJob) => {
    setJobs((prev) => ({ ...prev, [job.repository.toLowerCase()]: job }));
    if (job.status === 'running') setOpenJob(job.repository.toLowerCase());
  }, []);
  const seeJob = useCallback((job: PortJob) => {
    setJobs((prev) => ({ ...prev, [job.repository.toLowerCase()]: { ...job, seen: true } }));
    void markJobSeen(job.repository);
  }, []);
  const hideJob = useCallback(() => {
    const job = jobs[openJob];
    setOpenJob('');
    if (job && job.status !== 'running') {
      setJobs((prev) => ({ ...prev, [openJob]: { ...job, seen: true } }));
      void markJobSeen(job.repository);
    }
  }, [jobs, openJob]);

  const handleInstallPort = useCallback(
    async (repository: string, displayName: string, game = '', version = '') => {
      sound.confirmChime();
      const res = await installPort(repository, game, version);
      if (res.ok && res.data) {
        addJob(res.data);
        if (res.data.status !== 'running') showToast(`${displayName}: ${res.data.message}`);
      } else {
        sound.errorBuzz();
        showToast(res.error || L('No se pudo empezar la instalación.', 'The installation could not start.'));
      }
    },
    [addJob, showToast]
  );

  const openPortByRepo = useCallback(async (repository: string) => {
    const port = await fetchPortDetail(repository);
    if (port) setSelectedPort(port);
  }, []);

  const playById = useCallback(async (gameId: string) => {
    const game = state.library.find((g) => g.id === gameId);
    if (!game) return;
    setSelectedPort(null);
    sound.launchFanfare();
    showToast(`${t.toastLaunched} ${game.name}…`);
    await launchGame(gameId);
  }, [showToast, state.library, t.toastLaunched]);

  const handleFavorite = useCallback(
    async (game: GameItem) => {
      const next = !game.favorite;
      sound.togglePop(next);
      setState((prev) => ({
        ...prev,
        library: prev.library.map((g) => (g.id === game.id ? { ...g, favorite: next } : g)),
      }));
      await toggleFavorite(game.id);
      showToast(next ? t.toastFavoriteOn : t.toastFavoriteOff);
    },
    [showToast, t.toastFavoriteOff, t.toastFavoriteOn]
  );

  const updatePref = useCallback(async (patch: Partial<Preferences>) => {
    const nextPrefs = { ...prefs, ...patch };
    sound.enabled = nextPrefs.sounds;
    sound.volume = nextPrefs.sound_volume;
    sound.togglePop(true);
    setState((prev) => ({ ...prev, preferences: nextPrefs }));
    await saveSettings(patch);
  }, [prefs]);

  useEffect(() => {
    let active = true;
    setCoverPickerOpen(false);
    setCoverCandidates([]);
    setGameSection(null);
    if (!selectedGameId) {
      setDetail(null);
      return;
    }
    setDetailLoading(true);
    void (async () => {
      const d = await fetchGameDetail(selectedGameId);
      if (active) {
        setDetail(d);
        setDetailLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [selectedGameId]);

  // Back from the game: find out how it ended, so a crash can be reported from its page.
  useEffect(() => {
    if (!selectedGameId) return;
    const check = async () => {
      if (document.hidden) return;
      const fresh = await fetchGameDetail(selectedGameId);
      if (fresh) setDetail((prev) => (prev?.id === fresh.id ? fresh : prev));
    };
    const onReturn = () => void check();
    window.addEventListener('focus', onReturn);
    document.addEventListener('visibilitychange', onReturn);
    return () => { window.removeEventListener('focus', onReturn); document.removeEventListener('visibilitychange', onReturn); };
  }, [selectedGameId]);

  useEffect(() => {
    if (tab !== 'tools') return;
    let active = true;
    void (async () => {
      const res = await fetchHiddenGames();
      if (active && res) setHiddenGames(res.items);
    })();
    return () => {
      active = false;
    };
  }, [tab]);

  const handleApplyPreset = useCallback(
    async (game: GameItem, preset: GamePreset) => {
      sound.togglePop(true);
      setApplyingPresetId(preset.id);
      try {
        const res = await applyGamePreset(game.id, preset.id);
        if (res.ok && res.data?.applied) {
          showToast(`${t.toastProfile} ${res.data.preset_name}`);
          const fresh = await fetchGameDetail(game.id);
          if (fresh) setDetail(fresh);
        } else {
          sound.errorBuzz();
          showToast(res.error || L('No se pudo aplicar este perfil.', 'This profile could not be applied.'));
        }
      } finally {
        setApplyingPresetId(null);
      }
    },
    [showToast]
  );

  const handleRestorePreset = useCallback(
    async (game: GameItem) => {
      sound.backSwoop();
      const res = await restoreGamePreset(game.id);
      if (res.ok && res.data?.restored) {
        showToast(L('Ajustes anteriores restaurados.', 'Previous settings restored.'));
        const fresh = await fetchGameDetail(game.id);
        if (fresh) setDetail(fresh);
      } else {
        sound.errorBuzz();
        showToast(res.error || L('No se pudieron restaurar los ajustes.', 'The settings could not be restored.'));
      }
    },
    [showToast]
  );

  const handleSearchCovers = useCallback(
    async (game: GameItem) => {
      sound.confirmChime();
      setCoverPickerOpen(true);
      setCoverSearching(true);
      setCoverCandidates([]);
      try {
        const res = await searchGameCovers(game.id);
        if (res.ok && res.data) {
          setCoverCandidates(res.data.items);
          if (!res.data.items.length) showToast(L('No se encontraron carátulas.', 'No covers were found.'));
        } else {
          showToast(res.error || L('No se pudieron buscar carátulas.', 'Covers could not be searched.'));
        }
      } finally {
        setCoverSearching(false);
      }
    },
    [showToast]
  );

  const handlePickCover = useCallback(
    async (game: GameItem, candidate: CoverCandidate) => {
      sound.confirmChime();
      const res = await setGameCover(game.id, candidate);
      if (res.ok && res.data?.cover_path) {
        setState((prev) => ({
          ...prev,
          library: prev.library.map((g) => (g.id === game.id ? { ...g, cover_path: res.data!.cover_path } : g)),
        }));
        setCoverPickerOpen(false);
        showToast(L('Carátula actualizada.', 'Cover updated.'));
      } else {
        sound.errorBuzz();
        showToast(res.error || L('No se pudo descargar esa carátula.', 'That cover could not be downloaded.'));
      }
    },
    [showToast]
  );

  const handleOpenFolder = useCallback(
    async (game: GameItem) => {
      sound.confirmChime();
      const res = await openGameFolder(game.id);
      if (res.ok) {
        showToast(L('Carpeta abierta.', 'Folder opened.'));
      } else {
        sound.errorBuzz();
        showToast(res.error || L('No se encontró la carpeta del juego.', 'The game folder was not found.'));
      }
    },
    [showToast]
  );

  const handleHideGame = useCallback(
    async (game: GameItem) => {
      sound.backSwoop();
      const res = await setGameHidden(game.id, true);
      if (res) {
        setState((prev) => ({ ...prev, library: res.library }));
        setSelectedGameId(null);
        showToast(L('Juego oculto. Se recupera desde Ajustes, Herramientas.', 'Game hidden. It can be shown again from Settings, Tools.'));
      }
    },
    [showToast]
  );

  const openToolFor = useCallback((tool: OpenTool) => { sound.confirmChime(); setOpenTool(tool); }, []);
  const handleToolResult = useCallback(async (result: ToolResult) => {
    if (result.message) showToast(result.message);
    const live = await fetchState();
    if (live) setState(live);
    setPortVersion((v) => v + 1);
    setToolVersion((v) => v + 1);
    if (result.gone) { setSelectedGameId(null); setSelectedPort(null); }
    if (result.open_game) { setSelectedPort(null); setTab('library'); setSelectedGameId(result.open_game); }
    if (result.open_port) {
      const port = await fetchPortDetail(result.open_port);
      if (port) setSelectedPort(port);
    }
  }, [showToast]);
  const askFor = useCallback((view: 'new' | 'report', game: GameItem | null, crash?: GameCrash) => {
    setRequestStart((prev) => ({ game, view, crash, key: prev.key + 1 }));
    setSelectedPort(null);
    switchTab('requests');
  }, [switchTab]);

  const sidebarVisible = prefs.sidebar_visible !== false;

  const toggleSidebar = useCallback(() => {
    const next = !sidebarVisible;
    void updatePref({ sidebar_visible: next });
  }, [sidebarVisible, updatePref]);

  const closeGame = useCallback(() => {
    sound.backSwoop();
    changePage('out', () => { setHeading(null); setSelectedGameId(null); });
  }, []);

  const handleDeckAction = useCallback(
    (action: DeckAction) => {
      if (screenOff) { setScreenOff(false); return; }
      if (openJob && (action === 'toggleSidebar' || action === 'tabPrev' || action === 'tabNext' || action === 'search' || action === 'options')) return;
      if (action === 'toggleSidebar') {
        toggleSidebar();
        return;
      }
      if (action === 'tabPrev' || action === 'tabNext') {
        const now = place.current;
        const idx = TABS.indexOf(ADVANCED.includes(now) ? 'settings' : now);
        const next = TABS[(idx + (action === 'tabNext' ? 1 : TABS.length - 1)) % TABS.length];
        setSelectedPort(null);
        setSelectedUpdate(null);
        showRing();
        byKeys.current = true;
        switchTab(next);
        return;
      }
      if (action === 'search') {
        const notes = (document.activeElement as HTMLElement | null)?.closest<HTMLElement>('[data-scroll]');
        if (notes) { if ('opens' in notes.dataset) notes.click(); return; }
        sound.confirmChime();
        setSelectedGameId(null);
        window.setTimeout(() => searchRef.current?.focus(), 0);
        return;
      }
      if (action === 'left' || action === 'right' || action === 'up' || action === 'down') {
        if (scrollText(action)) return;
        if (moveFocus(action)) sound.navTick();
        return;
      }
      const focused = document.activeElement as HTMLElement | null;
      if (action === 'confirm') {
        if (focused && focused !== document.body) {
          if (focused.tagName === 'INPUT' && (focused as HTMLInputElement).type === 'text') focused.focus();
          else focused.click();
        } else focusFirst();
        return;
      }
      if (action === 'back') {
        const dialogs = document.querySelectorAll('[role="dialog"]');
        if (dialogs.length) {
          sound.backSwoop();
          dialogs[dialogs.length - 1].querySelector<HTMLElement>('[data-close]')?.click();
        } else if (selectedGame) {
          closeGame();
        } else if (ADVANCED.includes(tab)) switchTab('settings');
        else if (tab !== 'home') switchTab('home');
        return;
      }
      if (action === 'options') {
        const game = selectedGame || state.library.find((g) => g.id === focused?.dataset.game);
        if (game) void handleFavorite(game);
      }
    },
    [closeGame, handleFavorite, openJob, screenOff, selectedGame, state.library, switchTab, tab, toggleSidebar]
  );

  useDeckControls(handleDeckAction);
  useEffect(() => {
    const main = document.querySelector('.main-viewport');
    if (selectedGameId) {
      main?.scrollTo(0, 0);
      focusFirst(document.querySelector('.detail-page'));
    } else if (back.current.game) {
      // Back in the list: same place, same game.
      main?.scrollTo(0, back.current.top);
      focusContent(back.current.game);
      back.current.game = '';
    }
  }, [selectedGameId]);
  const glider = useRef<HTMLSpanElement>(null);
  const placed = useRef(false);
  const shell = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    placeGlider(glider.current, !placed.current);
    placed.current = true;
  });
  useEffect(() => (shell.current ? fadeClosedDialogs(shell.current) : undefined), [prefs.language]);

  const libraryPlatformOptions = useMemo(() => {
    const counts = new Map<string, number>();
    state.library.forEach((g) => counts.set(g.platform, (counts.get(g.platform) || 0) + 1));
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([name, count]) => ({ name, count }));
  }, [state.library]);

  const missingCoversCount = useMemo(() => state.library.filter((g) => !g.cover_path && !g.cover_url).length, [state.library]);
  const updateItems: UpdateItem[] = state.updates_items || [];
  const primaryVolume = (ecosystem?.storage || state.storage || [])[0];
  const secondaryVolume = (ecosystem?.storage || state.storage || [])[1];

  const sectionTitleMap: Record<TabId, string> = {
    home: t.navHome,
    library: t.navLibrary,
    ports: t.navPorts,
    updates: t.navUpdates,
    sync: 'PC',
    ps5: 'PS5',
    requests: L('Solicitudes', 'Requests'),
    settings: t.navSettings,
    emulators: L('Emuladores', 'Emulators'),
    emudeck: 'EmuDeck / ES-DE',
    bios: L('BIOS y partidas', 'BIOS and saves'),
    tools: t.navTools,
  };
  const activeSection: TabId = ADVANCED.includes(place.current) ? 'settings' : place.current;
  const sectionIcons: Partial<Record<TabId, React.ReactNode>> = {
    home: <Home size={18} />,
    library: <Library size={18} />,
    ports: <Compass size={18} />,
    updates: <Download size={18} />,
    sync: <Monitor size={18} />,
    ps5: <Gamepad2 size={18} />,
    requests: <MessageSquare size={18} />,
    settings: <Settings size={18} />,
  };
  const advancedPages: Array<{ id: TabId; icon: React.ReactNode; text: string }> = [
    { id: 'emulators', icon: <Cpu size={20} />, text: L('Cuáles están instalados y con qué se abre cada consola.', 'Which ones are installed and what opens each console.') },
    { id: 'emudeck', icon: <Layers size={20} />, text: L('Carpetas detectadas y espacio libre.', 'Detected folders and free space.') },
    { id: 'bios', icon: <Save size={20} />, text: L('Importar BIOS propias y abrir las carpetas de partidas.', 'Import your own BIOS files and open the save folders.') },
    { id: 'tools', icon: <Wrench size={20} />, text: L('Agregar juegos, extraer archivos, Steam, carpetas y ayuda.', 'Add games, extract files, Steam, folders and help.') },
  ];
  const runningJobs = Object.values(jobs).filter((j) => j.status === 'running');
  const pillJob = runningJobs.find((j) => (j.elapsed ?? 0) >= 0 && !j.message.startsWith(L('En espera', 'Waiting'))) ?? runningJobs[0]
    ?? Object.values(jobs).find((j) => j.seen === false && j.status !== 'cancelled');
  const jobGame = (job: PortJob) => state.library.find((g) => (job.game_id ? g.id === job.game_id : g.repository.toLowerCase() === job.repository.toLowerCase()));
  const jobCover = (job: PortJob) => {
    const game = jobGame(job);
    return game && (game.cover_path || game.cover_url) ? coverSrc(game) : job.repository.startsWith('tool:') ? undefined : portCoverSrc({ name: job.name, repository: job.repository, platform: '' });
  };
  const glyph = (key: 'a' | 'b' | 'x' | 'y') => {
    const shapes = { xbox: { a: 'A', b: 'B', x: 'X', y: 'Y' }, playstation: { a: '✕', b: '○', x: '□', y: '△' }, nintendo: { a: 'B', b: 'A', x: 'Y', y: 'X' } };
    return <span className={`btn-glyph ${key} ${prefs.buttons ?? 'xbox'}`}>{(shapes[prefs.buttons ?? 'xbox'] ?? shapes.xbox)[key]}</span>;
  };
  const openGame = (id: string) => {
    sound.confirmChime();
    back.current = { game: id, top: document.querySelector('.main-viewport')?.scrollTop ?? 0 };
    changePage('in', () => { setHeading(null); setSelectedGameId(id); });
  };
  const gameCard = (game: GameItem) => (
    <button key={game.id} type="button" className="game-card" data-game={game.id} onClick={() => openGame(game.id)}>
      <CoverGraphic game={game} showPlayPill onQuickPlay={(g) => void handlePlay(g)} />
      <div className="card-meta">
        <strong>{game.name}</strong>
        <span>{game.game_title || (game.kind === 'port' ? t.nativePort : game.platform)}</span>
      </div>
    </button>
  );
  const portCard = (port: CatalogPort) => <PortCard key={port.repository} port={port} job={jobs[port.repository.toLowerCase()]} onOpen={(p) => void handleOpenPortDetail(p)} />;

  return (
    <div
      key={prefs.language}
      ref={shell}
      className={`deck-shell ${sidebarVisible ? '' : 'sidebar-rail'}`}
      data-theme={prefs.theme}
      data-animations={prefs.animations ? 'true' : 'false'}
      style={{ ['--ambient' as string]: ambientColor }}
    >
      <AmbientCover src={ambientCover} />

      {/* LEFT NAVIGATION: with names, or folded to its icons */}
        <aside className="deck-sidebar" aria-label={L('Secciones de Deck Library', 'Deck Library sections')}>
          <div className="sidebar-brand">
            <div className="brand-icon">
              <img src="./app-icon.png" alt="Deck Library" />
            </div>
            <div className="brand-title" style={{ flex: 1 }}>
              <strong>DECK</strong>
              <span>LIBRARY</span>
            </div>
            <button
              type="button"
              className="sidebar-collapse-btn"
              title={sidebarVisible ? L('Plegar el menú (SELECT)', 'Fold the menu (SELECT)') : L('Desplegar el menú (SELECT)', 'Unfold the menu (SELECT)')}
              aria-label={sidebarVisible ? L('Plegar el menú', 'Fold the menu') : L('Desplegar el menú', 'Unfold the menu')}
              aria-expanded={sidebarVisible}
              onClick={toggleSidebar}
            >
              {sidebarVisible ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
            </button>
          </div>

          <nav className="sidebar-nav">
            <span className="nav-glider" ref={glider} aria-hidden="true" />
            {TABS.map((id) => (
              <button
                key={id}
                type="button"
                className={`sidebar-item ${activeSection === id ? 'active' : ''}`}
                aria-current={activeSection === id ? 'page' : undefined}
                title={sidebarVisible ? undefined : sectionTitleMap[id]}
                onClick={() => switchTab(id)}
              >
                <span className="sidebar-item-left">
                  {sectionIcons[id]}
                  <span>{sectionTitleMap[id]}</span>
                </span>
                {id === 'updates' && updateItems.length > 0 && <span className="nav-badge">{updateItems.length}</span>}
                {id === 'requests' && waiting > 0 && <span className="nav-badge">{waiting}</span>}
              </button>
            ))}
          </nav>

          <div className="sidebar-footer">
            {primaryVolume && (
              <button
                type="button"
                className={`sidebar-storage ${primaryVolume.low_space ? 'warn' : ''}`}
                onClick={() => switchTab('emudeck')}
                title={`${primaryVolume.label}: ${formatBytes(primaryVolume.free_bytes)} ${L('libres', 'free')}`}
              >
                <div className="sidebar-storage-head">
                  <span><HardDrive size={12} /> {L('Espacio libre', 'Free space')}</span>
                  <strong>{formatBytes(primaryVolume.free_bytes)}</strong>
                </div>
                <div className="sidebar-storage-bar">
                  <div style={{ width: `${Math.min(100, primaryVolume.used_percent)}%` }} />
                </div>
                {secondaryVolume && (
                  <div className="sidebar-storage-sub">
                    <span>microSD</span>
                    <span>{formatBytes(secondaryVolume.free_bytes)}</span>
                  </div>
                )}
              </button>
            )}
          </div>
        </aside>

      {/* RIGHT CONTENT COLUMN */}
      <div className="deck-content-col">
        {/* TOP BAR */}
        {!selectedGame ? (
          <header className="top-bar">
            <div className="top-section-heading">
              <h1 className="top-section-title">{sectionTitleMap[tab]}</h1>
              {ADVANCED.includes(tab) && <button type="button" className="console-picker-btn" onClick={() => switchTab('settings')}><ChevronLeft size={14} /> {t.navSettings}</button>}
            </div>

            <div className="top-right">
              <label className="search-pill">
                <Search size={15} />
                <input
                  ref={searchRef}
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    // Outside the catalogue, a search always lands on My games, which also offers matching ports.
                    if (tab !== 'ports' && tab !== 'library') setTab('library');
                  }}
                  type="text"
                  placeholder={tab === 'ports' ? L('Buscar ports por juego…', 'Search ports by game…') : t.searchPlaceholder}
                  aria-label={t.searchPlaceholder}
                />
                {search && <button type="button" className="search-clear" aria-label={L('Borrar búsqueda', 'Clear search')} onClick={() => setSearch('')}><X size={14} /></button>}
              </label>
              <div className="status-cluster">
                <Wifi size={15} />
                {sys.battery_percent !== null && (
                  <span className="status-battery">
                    {sys.charging ? <BatteryCharging size={16} /> : <BatteryMedium size={16} />}
                    {sys.battery_percent}%
                  </span>
                )}
                <span>{clock}</span>
              </div>
            </div>
          </header>
        ) : (
          <header className="top-bar">
            <div className="detail-topbar">
              <button
                type="button"
                className="back-pill"
                onClick={closeGame}
              >
                <ChevronLeft size={16} /> {t.backToLibrary}
              </button>
              <span className="detail-breadcrumb">DECK LIBRARY · {t.gameDetails}</span>
            </div>
            <div className="status-cluster">
              <Wifi size={15} />
              {sys.battery_percent !== null && (
                <span className="status-battery">
                  {sys.charging ? <BatteryCharging size={16} /> : <BatteryMedium size={16} />}
                  {sys.battery_percent}%
                </span>
              )}
              <span>{clock}</span>
            </div>
          </header>
        )}

      {/* MAIN VIEWPORT */}
      <main className="main-viewport">
        {selectedGame ? (
          <section className="detail-page page-enter" key={selectedGame.id}>
            <div className="detail-backdrop" />
            <div className="detail-hero">
              <div className="detail-cover-wrap">
                <CoverGraphic game={selectedGame} />
              </div>
              <div className="detail-info">
                <div className="detail-badges">
                  <span className="pill-crimson">
                    <ConsoleIcon platform={selectedGame.platform} size={15} />
                    <span>{selectedGame.kind === 'port' ? t.nativePort : selectedGame.platform}</span>
                  </span>
                  {selectedGame.version && (
                    <span className="pill-glass">
                      {selectedGame.version}
                      {selectedGame.size_gb ? ` · ${selectedGame.size_gb} GB` : ''}
                    </span>
                  )}
                </div>

                <h1 className="detail-title">{selectedGame.name}</h1>
                {selectedGame.note && selectedGame.note !== selectedGame.platform && <p className="detail-subtitle">{selectedGame.note}</p>}

                {selectedGame.missing_label && (
                  <div className="missing-callout" role="status">
                    <TriangleAlert size={16} />
                    <div>
                      <strong>{selectedGame.missing_label}</strong>
                      {selectedGame.missing_reason && <span> · {selectedGame.missing_reason}</span>}
                    </div>
                  </div>
                )}
                {selectedGame.missing_label && selectedGame.kind === 'port' && (
                  <LocatePanel
                    game={selectedGame}
                    notify={showToast}
                    onLocated={(library) => setState((prev) => ({ ...prev, library }))}
                  />
                )}

                {detail?.id === selectedGame.id && detail.native_ports && (
                  <NativePortPanel
                    ports={detail.native_ports}
                    onPlay={(id) => void playById(id)}
                    onInstall={(port) => {
                      void openPortByRepo(port.repository);
                      void handleInstallPort(port.repository, port.name, selectedGame.id);
                    }}
                    onOpen={(repository) => void openPortByRepo(repository)}
                  />
                )}
                <div className="action-row">
                  <button
                    type="button"
                    data-first
                    className="btn-tactile btn-play-glow btn-big"
                    onClick={() => void handlePlay(selectedGame)}
                  >
                    <Play size={18} fill="currentColor" /> {selectedGame.kind === 'emulated' && detail?.native_ports?.some((p) => p.working) ? L('Jugar con el emulador', 'Play with the emulator') : t.play}
                  </button>
                  {!selectedGame.in_steam && (
                    <button type="button" className="btn-tactile btn-big" onClick={() => void handleAddToSteam(selectedGame)}>
                      <Gamepad2 size={17} /> {t.addToSteam}
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-tactile btn-round"
                    title={L('Favorito', 'Favorite')}
                    aria-label={L('Favorito', 'Favorite')}
                    aria-pressed={selectedGame.favorite}
                    onClick={() => void handleFavorite(selectedGame)}
                  >
                    <Star size={16} fill={selectedGame.favorite ? '#fbbf24' : 'none'} color={selectedGame.favorite ? '#fbbf24' : 'currentColor'} />
                  </button>
                </div>

                <div className="tech-tags">
                  {selectedGame.in_steam && <span className="tech-tag verified"><CheckCircle2 size={13} /> {t.inSteam}</span>}
                  {selectedGame.tags.map((tag) => (
                    <span
                      key={tag}
                      className={`tech-tag ${tag.toLowerCase().includes('verific') ? 'verified' : ''}`}
                    >
                      {tag.toLowerCase().includes('verific') && <CheckCircle2 size={13} />}
                      {tag}
                    </span>
                  ))}
                  {selectedGame.repository && !selectedGame.repository.startsWith('web/') && (
                    <button
                      type="button"
                      className="tech-tag"
                      style={{ cursor: 'pointer' }}
                      onClick={() => {
                        sound.confirmChime();
                        void openExternal(`https://github.com/${selectedGame.repository}`);
                      }}
                    >
                      <ExternalLink size={12} /> {selectedGame.repository}
                    </button>
                  )}
                </div>
              </div>
            </div>

            {detail?.last_crash && (
              <div className="port-job error" role="status">
                <TriangleAlert size={18} />
                <span>{detail.last_crash.reported
                  ? `${L('El juego se cerró con un error. Reporte enviado', 'The game closed with an error. Report sent')}: ${detail.last_crash.reported}.`
                  : L('La última vez el juego se cerró con un error.', 'The last time, the game closed with an error.')}</span>
                {!detail.last_crash.reported && <button type="button" className="btn-tactile" onClick={() => askFor('report', selectedGame, detail.last_crash ?? undefined)}><Bug size={16} /> {L('Reportar el error', 'Report the error')}</button>}
                {selectedGame.platform === 'Switch' && <button type="button" className="btn-tactile" onClick={() => openToolFor({ id: 'eden-version-game', target: selectedGame.id })}>{L('Cambiar la versión de Eden', 'Change the Eden version')}</button>}
              </div>
            )}

            <div className="profiles-section">
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 12 }}>
                <h3 style={{ margin: 0 }}>{t.performanceProfile}</h3>
                {detail?.can_restore && (
                  <button
                    type="button"
                    className="console-picker-btn"
                    onClick={() => void handleRestorePreset(selectedGame)}
                  >
                    <RotateCcw size={14} /> {L('Restaurar ajustes anteriores', 'Restore previous settings')}
                  </button>
                )}
              </div>

              {detailLoading ? (
                <p style={{ margin: 0, color: 'var(--dim)' }}>{L('Cargando perfiles…', 'Loading profiles…')}</p>
              ) : detail && detail.presets.length > 0 ? (
                <div className="profiles-grid">
                  {detail.presets.map((p) => {
                    const low = p.name.toLowerCase();
                    const icon = low.includes('rendimiento') || low.includes('performance')
                      ? <Zap size={20} color="#2dd4bf" />
                      : low.includes('calidad') || low.includes('quality')
                        ? <Sparkles size={20} color="#fbbf24" />
                        : low.includes('compatib')
                          ? <ShieldCheck size={20} color="#60a5fa" />
                          : <Leaf size={20} color="#34d399" />;
                    const busy = applyingPresetId === p.id;
                    // "Switch — Quality" on the page of a Switch game: the console is already said above.
                    const name = p.name.startsWith(`${selectedGame.platform} — `) ? p.name.slice(selectedGame.platform.length + 3) : p.name;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        className={`profile-card ${p.applied ? 'active' : ''}`}
                        disabled={busy || !p.automatic}
                        onClick={() => void handleApplyPreset(selectedGame, p)}
                      >
                        <span className="profile-icon">{icon}</span>
                        <span className="profile-body">
                          <span className="profile-head">
                            <strong>{name}</strong>
                            {p.applied && <span className="active-pill">{t.activeBadge}</span>}
                          </span>
                          <span>
                            {busy
                              ? L('Aplicando perfil…', 'Applying profile…')
                              : p.preview_error
                                ? p.preview_error
                                : p.objective || L(`${p.changes_count} ajustes`, `${p.changes_count} settings`)}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div className="glass-panel" style={{ padding: '14px 18px' }}>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>
                    {L('Todavía no hay perfiles para este juego. Se puede jugar con sus ajustes actuales.', 'There are no profiles for this game yet. It can be played with its current settings.')}
                  </p>
                </div>
              )}
            </div>

            <GameSections game={selectedGame} tools={gameTools} onOpen={setGameSection} />
          </section>
        ) : bridgeOffline ? (
          <section className="page-enter" key="offline">
            <div className="glass-panel" style={{ maxWidth: 620, margin: '48px auto', alignItems: 'flex-start' }}>
              <h2 style={{ margin: 0, fontFamily: 'var(--font-display)' }}>{L('No se pudo abrir la biblioteca', 'The library could not be opened')}</h2>
              <p style={{ margin: 0, color: 'var(--dim)', lineHeight: 1.5 }}>
                {L('Deck Library no respondió. Si sigue igual, cerrar la app y volver a abrirla.', 'Deck Library did not respond. If it stays like this, close the app and open it again.')}
              </p>
              <div className="action-row">
                <button type="button" className="btn-tactile btn-accent-glow" onClick={() => void loadLiveState()}>
                  <RefreshCw size={16} /> {L('Reintentar', 'Try again')}
                </button>
              </div>
            </div>
          </section>
        ) : loading ? (
          <section className="page-enter" key="loading">
            <div className="glass-panel" style={{ maxWidth: 420, margin: '72px auto', alignItems: 'center', textAlign: 'center' }}>
              <RefreshCw size={24} color="#22d3ee" />
              <strong>{L('Cargando los juegos…', 'Loading your games…')}</strong>
            </div>
          </section>
        ) : tab === 'home' ? (
          <section className="page-enter" key="home">
            {state.library.length > 0 && heroGame ? (
              <>
                <div className="home-hero">
                  <div className="home-hero-cover"><CoverGraphic game={heroGame} /></div>
                  <div>
                    <div className="home-eyebrow">
                      <ConsoleIcon platform={heroGame.platform} size={14} />
                      <span>{heroGame.platform}</span>
                    </div>
                    <h2>{heroGame.name}</h2>
                    <div className="action-row">
                      <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => void handlePlay(heroGame)}>
                        <Play size={18} fill="currentColor" /> {t.play}
                      </button>
                      <button type="button" className="btn-tactile btn-big" onClick={() => openGame(heroGame.id)}>{L('Ver detalles', 'Details')}</button>
                    </div>
                  </div>
                </div>
                <div className="row-head">
                  <h2>{t.homeContinue}</h2>
                  <button type="button" className="console-picker-btn" onClick={() => switchTab('library')}>{L(`Ver todos mis juegos (${state.library.length})`, `See all my games (${state.library.length})`)}</button>
                </div>
                <div className="cover-grid">{homeGames.slice(1, 7).map(gameCard)}</div>
              </>
            ) : (
              <div className="welcome">
                <h2>{L('¿Por dónde empezar?', 'Where to start?')}</h2>
                <button type="button" data-first disabled={scanning} onClick={() => void handleRescan()}>
                  <Search size={24} />
                  <span><strong>{L('Buscar mis juegos', 'Find my games')}</strong><small>{L('Agrega los juegos que ya están en esta Deck.', 'Adds the games already on this Deck.')}</small></span>
                </button>
                <button type="button" onClick={() => switchTab('ports')}>
                  <Compass size={24} />
                  <span><strong>{t.navPorts}</strong><small>{L('Juegos de consola que funcionan sin emulador, con la copia propia.', 'Console games that run without an emulator, using your own copy.')}</small></span>
                </button>
                <button type="button" onClick={() => switchTab('sync')}>
                  <ArrowLeftRight size={24} />
                  <span><strong>{t.navSync}</strong><small>{L('Enviar juegos y partidas por la red de casa.', 'Send games and saves over the home network.')}</small></span>
                </button>
              </div>
            )}
            {newPorts.length > 0 && (
              <>
                <div className="row-head">
                  <h2>{L('Ports nuevos', 'New ports')}</h2>
                  <button type="button" className="console-picker-btn" onClick={() => { setPortFilter('All'); setPortTab('new'); switchTab('ports'); }}>{L('Ver todos los ports', 'See all ports')}</button>
                </div>
                <div className="ports-grid">{newPorts.map(portCard)}</div>
              </>
            )}
          </section>
        ) : tab === 'library' ? (
          <section className="page-enter" key="library">
            <div className="toolbar-strip">
              <div className="toolbar-left">
                <div className="segment-group" role="group" aria-label={L('Qué juegos mostrar', 'Which games to show')}>
                  {(
                    [
                      ['all', L('Todos', 'All')],
                      ['ports', L('Ports', 'Ports')],
                      ['emulators', L('Con emulador', 'Emulated')],
                      ['favorites', L('Favoritos', 'Favorites')],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      aria-pressed={kindFilter === id}
                      className={`segment-btn ${kindFilter === id ? 'active' : ''}`}
                      onClick={() => {
                        sound.togglePop(true);
                        setKindFilter(id);
                      }}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <ConsolePicker
                  value={platformFilter}
                  options={libraryPlatformOptions}
                  allLabel={L('Todas las consolas', 'All consoles')}
                  onChange={(plat) => {
                    setPlatformFilter(plat);
                  }}
                />
              </div>

              <div className="toolbar-right">
                <span className="toolbar-count" role="status">{filteredLibrary.length} {L('juegos', 'games')}</span>
                {missingCoversCount > 0 && (
                  <button
                    type="button"
                    className="console-picker-btn"
                    disabled={autofillingCovers}
                    onClick={() => void handleAutofillCovers(false)}
                  >
                    <Image size={14} />
                    <span>{autofillingCovers ? L('Buscando…', 'Searching…') : `${L('Completar portadas', 'Fill in covers')} (${missingCoversCount})`}</span>
                  </button>
                )}
                <button
                  type="button"
                  className="console-picker-btn"
                  disabled={scanning}
                  onClick={() => void handleRescan()}
                >
                  <RefreshCw size={14} />
                  <span>{scanning ? L('Buscando…', 'Searching…') : t.rescanLibrary}</span>
                </button>
              </div>
            </div>

            {filteredLibrary.length > 0 ? (
              <div className="cover-grid">{filteredLibrary.map(gameCard)}</div>
            ) : (
              <div className="empty-panel">
                <strong>
                  {!state.library.length ? L('Todavía no hay juegos', 'No games yet')
                    : kindFilter === 'favorites' && !search ? L('Todavía no hay favoritos. Se agregan con la estrella de cada juego.', 'No favorites yet. Add them with the star on each game.')
                    : L('Ningún juego coincide', 'No games match')}
                </strong>
                {state.library.length > 0 && (
                  <button type="button" className="btn-tactile" onClick={() => { setKindFilter('all'); setPlatformFilter('All'); setSearch(''); }}>{L('Ver todos los juegos', 'See all games')}</button>
                )}
              </div>
            )}
            {foundPorts.length > 0 && (
              <>
                <div className="row-head">
                  <h2>{L('Ports para instalar', 'Ports to install')}</h2>
                  <button type="button" className="console-picker-btn" onClick={() => { setPortFilter('All'); setPortTab('all'); switchTab('ports'); }}>{L('Buscar en todos los ports', 'Search all ports')}</button>
                </div>
                <div className="ports-grid">{foundPorts.map(portCard)}</div>
              </>
            )}
          </section>
        ) : tab === 'ports' ? (
          <PortsSection
            search={search}
            onClearSearch={() => setSearch('')}
            tab={portTab}
            onTab={setPortTab}
            platform={portFilter}
            onPlatform={setPortFilter}
            jobs={jobs}
            version={portVersion}
            onOpen={(port) => void handleOpenPortDetail(port)}
          />
        ) : tab === 'emulators' ? (
          <EmulatorsSection
            ecosystem={ecosystem}
            switch2Emulators={state.switch2_emulators.emulators}
            language={prefs.language}
          />
        ) : tab === 'emudeck' ? (
          <EmuDeckSection
            ecosystem={ecosystem}
            onEcosystemChange={setEcosystem}
            showToast={showToast}
          />
        ) : tab === 'bios' ? (
          <BiosSavesSection
            ecosystem={ecosystem}
            onEcosystemChange={setEcosystem}
            showToast={showToast}
          />
        ) : tab === 'sync' ? (
          <SyncSection
            sync={state.sync}
            ecosystem={ecosystem}
            onSyncChange={setSync}
            onEcosystemChange={setEcosystem}
            showToast={showToast}
          />
        ) : tab === 'ps5' ? (
          <Ps5Section jobs={jobs} onJob={(job) => setJobs((prev) => ({ ...prev, [job.repository.toLowerCase()]: job }))} onSeen={seeJob} onResult={(result) => { if (result.message) showToast(result.message); }} />
        ) : tab === 'requests' ? (
          <RequestsSection key={requestStart.key} overview={requests} reload={loadRequests} library={state.library} start={requestStart.game} startView={requestStart.view} crash={requestStart.crash} notify={showToast} />
        ) : tab === 'tools' ? (
          <section className="page-enter" key="tools">
            <ToolList scope="app" version={toolVersion} onOpen={openToolFor} />
            <div className="glass-panel" style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
                    <Image size={18} color="#22d3ee" />
                    <strong>{L('Carátulas', 'Covers')}</strong>
                  </div>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>
                    {L('Descarga las que faltan y cambia las cuadradas, apaisadas o chicas por una vertical del mismo juego. La anterior queda guardada.', 'Downloads missing covers and replaces square, wide or small ones with a vertical cover of the same game. The previous one is kept.')}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn-tactile btn-accent-glow"
                  disabled={autofillingCovers}
                  onClick={() => void handleAutofillCovers(true)}
                >
                  <Image size={15} /> {autofillingCovers ? L('Descargando…', 'Downloading…') : L('Mejorar carátulas', 'Improve covers')}
                </button>
              </div>
            </div>
            {hiddenGames.length > 0 && (
              <div className="glass-panel" style={{ marginBottom: 16 }}>
                <strong style={{ fontFamily: 'var(--font-display)' }}>{L('Juegos ocultos', 'Hidden games')} ({hiddenGames.length})</strong>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {hiddenGames.map((hg) => (
                    <div key={hg.id} className="setting-row" style={{ padding: '6px 0' }}>
                      <span>{hg.name} <small style={{ color: 'var(--dim)' }}>· {hg.platform}</small></span>
                      <button
                        type="button"
                        className="console-picker-btn"
                        onClick={async () => {
                          sound.confirmChime();
                          const res = await setGameHidden(hg.id, false);
                          if (res) {
                            setState((prev) => ({ ...prev, library: res.library }));
                            setHiddenGames((prev) => prev.filter((x) => x.id !== hg.id));
                            showToast(L(`${hg.name} volvió a la biblioteca.`, `${hg.name} is back in the library.`));
                          }
                        }}
                      >
                        <RotateCcw size={13} /> {L('Mostrar de nuevo', 'Show again')}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        ) : tab === 'updates' ? (
          <section className="page-enter" key="updates">
            <div className="section-head">
              <div>
                <p>{L('Versiones nuevas de los ports instalados y de Deck Library.', 'New versions of installed ports and of Deck Library.')}</p>
              </div>
              <button
                type="button"
                className="btn-tactile btn-accent-glow"
                disabled={checkingUpdates}
                onClick={async () => {
                  sound.confirmChime();
                  setCheckingUpdates(true);
                  try {
                    const res = await checkUpdatesNow();
                    if (res) {
                      setState((prev) => ({ ...prev, updates_count: res.count, updates_items: res.items }));
                      if (res.rate_limited) showToast(t.updatesRateLimited);
                      else if (res.incomplete) showToast(t.updatesIncomplete);
                      else showToast(res.count > 0 ? L(`${res.count} actualizaciones disponibles`, `${res.count} updates available`) : t.updatesEmpty);
                    }
                  } finally {
                    setCheckingUpdates(false);
                  }
                }}
              >
                <RefreshCw size={15} /> {checkingUpdates ? L('Comprobando…', 'Checking…') : t.checkUpdates}
              </button>
            </div>
            <div className="glass-panel">
              {updateItems.length > 0 ? (
                <div className="ports-grid update-grid">
                  {updateItems.map((item) => {
                    const job = item.repository ? jobs[item.repository.toLowerCase()] : undefined;
                    const cover = artPathSrc(item.cover_path);
                    const plat = item.kind === 'wii' ? 'Wii' : item.kind === 'app' ? 'Linux' : 'PC';
                    return (
                      <article
                        key={item.id}
                        className="port-card-rich clickable"
                        data-card
                        tabIndex={0}
                        aria-label={`${item.name}: ${L('ver los cambios', 'see what changed')}`}
                        style={{ ['--card-accent' as string]: '#38bdf8' }}
                        onClick={() => void handleOpenUpdateDetail(item)}
                      >
                        <PortCoverThumb title={item.name} platform={plat} src={cover} />
                        <div className="port-card-body">
                          <div className="port-card-top">
                            <span className="pill-glass" style={{ padding: '4px 9px', fontSize: '0.72rem' }}>
                              {item.installed || t.installedBadge} <ArrowRight size={11} /> <strong style={{ color: '#4ade80' }}>{item.latest}</strong>
                            </span>
                            <span className="pill-glass" style={{ padding: '3px 8px', fontSize: '0.68rem', textTransform: 'uppercase' }}>
                              {item.kind === 'wii' ? 'WiiCompiled' : item.kind === 'app' ? 'Deck Library' : 'Port'}
                            </span>
                          </div>
                          <h3>{item.name}</h3>
                          <p>{item.notes || item.label}</p>
                          <div className="port-card-foot">
                            <span className="repo-code">{job?.message || (item.failed && L('El último intento no terminó', 'The last attempt did not finish')) || L('Ver los cambios', 'See what changed')}</span>
                            <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                              {item.can_update ? (
                                <button
                                  type="button"
                                  className="btn-tactile btn-play-glow"
                                  style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                                  disabled={job?.status === 'running'}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    void handleInstallPort(item.repository, item.name);
                                  }}
                                >
                                  <Download size={13} /> {job?.status === 'running' ? L('Actualizando…', 'Updating…') : L('Actualizar', 'Update')}
                                </button>
                              ) : item.tool ? (
                                <button
                                  type="button"
                                  className="btn-tactile btn-play-glow"
                                  style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    openToolFor({ id: item.tool!, target: '' });
                                  }}
                                >
                                  <Download size={13} /> {L('Actualizar', 'Update')}
                                </button>
                              ) : null}
                              {item.page && (
                                <button
                                  type="button"
                                  className="btn-tactile"
                                  aria-label={L('Abrir la página del proyecto', 'Open the project page')}
                                  style={{ height: 32, padding: '0 10px', fontSize: '0.76rem' }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    sound.confirmChime();
                                    void openExternal(item.page);
                                  }}
                                >
                                  <ExternalLink size={13} />
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p style={{ margin: 0, color: 'var(--dim)' }}>{t.updatesEmpty}</p>
              )}
            </div>
          </section>
        ) : (
          <section className="page-enter" key="settings">
            <div className="settings-grid">
              <div className="glass-panel">
                <div className="setting-row">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    {prefs.sounds ? <Volume2 size={18} color="#22d3ee" /> : <VolumeX size={18} />}
                    <strong>{t.settingsSound}</strong>
                  </div>
                  <button
                    type="button"
                    className={`toggle-switch ${prefs.sounds ? 'on' : ''}`}
                    aria-pressed={prefs.sounds}
                    onClick={() => void updatePref({ sounds: !prefs.sounds })}
                  >
                    <span className="toggle-knob" />
                  </button>
                </div>
                <div className="setting-row">
                  <span>{t.settingsVolume}</span>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={prefs.sound_volume}
                    onChange={(e) => void updatePref({ sound_volume: Number(e.target.value) })}
                  />
                </div>
                <div className="setting-row">
                  <strong>{t.settingsAnimations}</strong>
                  <button
                    type="button"
                    className={`toggle-switch ${prefs.animations ? 'on' : ''}`}
                    aria-pressed={prefs.animations}
                    onClick={() => void updatePref({ animations: !prefs.animations })}
                  >
                    <span className="toggle-knob" />
                  </button>
                </div>
              </div>

              <div className="glass-panel">
                <div className="setting-row">
                  <strong>{t.settingsLanguage}</strong>
                  <div className="segment-group">
                    {(['es', 'en'] as const).map((lng) => (
                      <button
                        key={lng}
                        type="button"
                        className={`segment-btn ${prefs.language === lng ? 'active' : ''}`}
                        onClick={() => void updatePref({ language: lng })}
                      >
                        {lng === 'es' ? 'Español' : 'English'}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="setting-row">
                  <strong>{t.settingsTheme}</strong>
                  <div className="segment-group">
                    {(['dark', 'light'] as const).map((th) => (
                      <button
                        key={th}
                        type="button"
                        className={`segment-btn ${prefs.theme === th ? 'active' : ''}`}
                        onClick={() => void updatePref({ theme: th })}
                      >
                        {th === 'dark' ? L('Oscuro', 'Dark') : L('Claro', 'Light')}
                      </button>
                    ))}
                  </div>
                </div>
                {([
                  [L('Tamaño', 'Size'), 'ui_scale', [[1, L('Normal', 'Normal')], [1.12, L('Grande', 'Large')], [1.25, L('Muy grande', 'Very large')]]],
                  [L('Al abrir', 'Open on'), 'start_page', [['home', t.navHome], ['library', t.navLibrary], ['ports', L('Ports', 'Ports')]]],
                  [L('Botones del mando', 'Controller buttons'), 'buttons', [['xbox', 'Xbox / Deck'], ['playstation', 'PlayStation'], ['nintendo', 'Nintendo']]],
                ] as Array<[string, keyof Preferences, Array<[string | number, string]>]>).map(([label, key, options]) => (
                  <div key={key} className="setting-row">
                    <strong>{label}</strong>
                    <div className="segment-group" role="group" aria-label={label}>
                      {options.map(([value, name]) => (
                        <button key={value} type="button" aria-pressed={prefs[key] === value} className={`segment-btn ${prefs[key] === value ? 'active' : ''}`} onClick={() => void updatePref({ [key]: value } as Partial<Preferences>)}>{name}</button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="row-head"><h2>{L('Más opciones', 'More options')}</h2></div>
            <div className="advanced-grid">
              {advancedPages.map((page) => (
                <button key={page.id} type="button" onClick={() => switchTab(page.id)}>
                  {page.icon}
                  <span><strong>{sectionTitleMap[page.id]}</strong><small>{page.text}</small></span>
                </button>
              ))}
            </div>
          </section>
        )}
      </main>

      {/* FLOATING BOTTOM CONTROLLER BAR */}
      <footer className="bottom-bar-wrap">
        <div className="bottom-bar">
          <div className="hints-group">
            {selectedGame ? (
              <>
                <span className="hint-item">{glyph('a')} {t.selectHint}</span>
                <span className="hint-item">{glyph('x')} {t.searchHint}</span>
                <span className="hint-item">{glyph('y')} {L('Favorito', 'Favorite')}</span>
                <span className="hint-item">{glyph('b')} {t.backHint}</span>
              </>
            ) : (
              <>
                <span className="hint-item">{glyph('a')} {t.selectHint}</span>
                <span className="hint-item">{glyph('x')} {t.searchHint}</span>
                <span className="hint-item">{glyph('y')} {t.optionsHint}</span>
                <span className="hint-item"><span className="btn-glyph bumper">L1 / R1</span> {t.tabsHint}</span>
                <span className="hint-item"><span className="btn-glyph bumper">SELECT</span> {L('Menú', 'Menu')}</span>
                <span className="hint-item">{glyph('b')} {t.backHint}</span>
              </>
            )}
          </div>
          {pillJob && <JobPill job={pillJob} more={runningJobs.length - 1} onOpen={() => { sound.confirmChime(); setOpenJob(pillJob.repository.toLowerCase()); }} onScreenOff={() => setScreenOff(true)} />}
          <div className={`deckstop-pill ${pillJob ? 'aside' : ''}`}>
            {state.sync.paired ? (
              <>
                <span className={`live-dot ${state.sync.online ? '' : 'offline'}`} />
                <span>{state.sync.online ? t.deckstopOnline : t.deckstopOffline}</span>
              </>
            ) : (
              <span style={{ color: 'var(--dim)' }}>{state.library.length} {L('juegos', 'games')}</span>
            )}
          </div>
        </div>
      </footer>
      </div>

      {selectedPort && (
        <PortPage
          key={selectedPort.repository}
          port={selectedPort}
          job={jobs[selectedPort.repository.toLowerCase()]}
          version={portVersion}
          onClose={() => setSelectedPort(null)}
          onInstall={(chosen) => void handleInstallPort(selectedPort.repository, selectedPort.game_title || selectedPort.name, '', chosen)}
          onOpenPort={(repository) => void openPortByRepo(repository)}
          onPlay={(id) => void playById(id)}
          onJob={addJob}
          onTool={openToolFor}
          onOpenGame={(id) => {
            setSelectedPort(null);
            setTab('library');
            setSelectedGameId(id);
          }}
        />
      )}

      {/* UPDATE CHANGELOG MODAL */}
      {selectedUpdate && (
        <div className="modal-backdrop" onClick={() => setSelectedUpdate(null)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label={selectedUpdate.name} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <span className="pill-glass" style={{ padding: '5px 11px', fontSize: '0.78rem' }}>
                {selectedUpdate.installed || t.installedBadge} <ArrowRight size={12} /> <strong style={{ color: '#4ade80' }}>{selectedUpdate.latest}</strong>
              </span>
              <button type="button" className="console-picker-btn" data-close onClick={() => setSelectedUpdate(null)}>
                <X size={14} /> {L('Cerrar', 'Close')}
              </button>
            </div>

            <div className="modal-hero">
              <PortCoverThumb
                title={selectedUpdate.name}
                platform={selectedUpdate.kind === 'wii' ? 'Wii' : selectedUpdate.kind === 'app' ? 'Linux' : 'PC'}
                src={artPathSrc(selectedUpdate.cover_path)}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 }}>
                <h2 style={{ margin: 0, fontFamily: 'var(--font-display)', fontSize: '1.4rem' }}>
                  {selectedUpdate.name}
                </h2>
                <span className="repo-code">{selectedUpdate.repository || selectedUpdate.label}</span>
              </div>
            </div>

            <div>
              <strong style={{ display: 'block', marginBottom: 8, fontSize: '0.88rem', fontFamily: 'var(--font-display)' }}>
                {L('Cambios de esta versión', 'Changes in this version')}
              </strong>
              <Changelog
                title={`${selectedUpdate.name} ${selectedUpdate.latest}`}
                text={changelogLoading ? '' : updateChangelog}
                empty={changelogLoading ? L('Cargando…', 'Loading…') : L('El proyecto no publicó notas de esta versión.', 'The project published no notes for this version.')}
              />
            </div>

            <div className="action-row" style={{ justifyContent: 'flex-end' }}>
              {selectedUpdate.can_update ? (
                <button
                  type="button"
                  className="btn-tactile btn-play-glow"
                  disabled={jobs[selectedUpdate.repository.toLowerCase()]?.status === 'running'}
                  onClick={() => void handleInstallPort(selectedUpdate.repository, selectedUpdate.name)}
                >
                  <Download size={16} />
                  {jobs[selectedUpdate.repository.toLowerCase()]?.status === 'running' ? L('Actualizando…', 'Updating…') : L('Actualizar', 'Update')}
                </button>
              ) : selectedUpdate.tool ? (
                <button
                  type="button"
                  className="btn-tactile btn-play-glow"
                  onClick={() => {
                    openToolFor({ id: selectedUpdate.tool!, target: '' });
                    setSelectedUpdate(null);
                  }}
                >
                  <Download size={16} /> {L('Actualizar', 'Update')}
                </button>
              ) : null}
              {selectedUpdate.page && (
                <button
                  type="button"
                  className="btn-tactile"
                  onClick={() => {
                    sound.confirmChime();
                    void openExternal(selectedUpdate.page);
                  }}
                >
                  <ExternalLink size={15} /> {L('Página del proyecto', 'Project page')}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {selectedGame && gameSection && (
        <SectionDialog
          key={gameSection}
          id={gameSection}
          game={selectedGame}
          tools={gameTools}
          onClose={() => setGameSection(null)}
          actions={{
            tool: (id) => openToolFor({ id, target: selectedGame.id }),
            addToSteam: () => void handleAddToSteam(selectedGame),
            findCover: () => void handleSearchCovers(selectedGame),
            folder: () => void handleOpenFolder(selectedGame),
            portFiles: selectedGame.kind === 'port' && selectedGame.repository ? () => { setGameSection(null); void openPortByRepo(selectedGame.repository); } : undefined,
            hide: () => void handleHideGame(selectedGame),
            ask: () => { setGameSection(null); askFor('new', selectedGame); },
            report: () => { setGameSection(null); askFor('report', selectedGame); },
          }}
        >
          {gameSection === 'help' && detail && detail.diagnostics.length > 0 && (
            <details className="section-tech">
              <summary>{L('Información técnica', 'Technical information')}</summary>
              {detail.diagnostics.map((d) => <span key={d.text} className={d.ok ? 'ok' : 'bad'}>{d.ok ? '✓' : '✗'} {d.text}</span>)}
            </details>
          )}
        </SectionDialog>
      )}
      {selectedGame && coverPickerOpen && (
        <div className="modal-backdrop" onClick={() => setCoverPickerOpen(false)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label={L('Elegir carátula', 'Choose a cover')} onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div><h2>{L('Elegir carátula', 'Choose a cover')}</h2><p>{selectedGame.name}</p></div>
              <button type="button" className="console-picker-btn" data-close data-first onClick={() => setCoverPickerOpen(false)}><X size={14} /> {L('Cerrar', 'Close')}</button>
            </div>
            {coverSearching ? (
              <p className="tool-info" role="status">{L('Buscando carátulas…', 'Searching for covers…')}</p>
            ) : coverCandidates.length > 0 ? (
              <div className="cover-picker-grid">
                {coverCandidates.map((cand) => (
                  <button key={cand.url} type="button" className="cover-candidate-card" onClick={() => void handlePickCover(selectedGame, cand)}>
                    <img src={cand.url} alt={cand.title} loading="lazy" />
                    <span>{cand.provider}</span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="tool-info">{L('No se encontraron carátulas para este juego.', 'No covers were found for this game.')}</p>
            )}
          </div>
        </div>
      )}
      {openTool && (
        <ToolDialog key={`${openTool.id}:${openTool.target}`} tool={openTool} jobs={jobs} onJob={addJob} onClose={() => setOpenTool(null)} onResult={(result) => void handleToolResult(result)} />
      )}

      {jobs[openJob] && (
        <JobWindow
          key={openJob}
          job={jobs[openJob]}
          cover={jobCover(jobs[openJob])}
          platform={jobGame(jobs[openJob])?.platform ?? 'PC'}
          onHide={hideJob}
          onScreenOff={() => setScreenOff(true)}
          onReported={(id) => setJobs((prev) => ({ ...prev, [openJob]: { ...prev[openJob], reported: id } }))}
          onRetry={jobs[openJob].status === 'error' && (jobs[openJob].kind === 'update' || jobs[openJob].kind === 'install') ? () => void handleInstallPort(jobs[openJob].repository, jobs[openJob].name, '', jobs[openJob].version) : undefined}
          onPlay={jobs[openJob].status === 'done' && jobGame(jobs[openJob]) ? () => { const id = jobGame(jobs[openJob])!.id; hideJob(); void playById(id); } : undefined}
          onContinue={jobs[openJob].status === 'needs_files' ? () => { const repository = jobs[openJob].repository; hideJob(); void openPortByRepo(repository); } : undefined}
        />
      )}
      {screenOff && <ScreenOff onWake={() => setScreenOff(false)} />}

      {toast && (
        <div className="toast-banner" role="status">
          <CheckCircle2 size={16} color="#22d3ee" />
          <span>{toast}</span>
        </div>
      )}
    </div>
  );
}
