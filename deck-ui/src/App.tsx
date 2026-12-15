import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
  EyeOff,
  FolderOpen,
  Gamepad2,
  HardDrive,
  Home,
  Image,
  Layers,
  Leaf,
  Library,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Settings,
  Sparkles,
  Star,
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
  type CatalogPort,
  type CoverCandidate,
  type EcosystemSummary,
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
  fetchEcosystem,
  fetchGameDetail,
  fetchHiddenGames,
  fetchJobs,
  fetchMissingCovers,
  fetchPortDetail,
  fetchState,
  fetchUpdateNotes,
  getSystemStatus,
  installPort,
  launchGame,
  openClassicGtk,
  openExternal,
  openGameFolder,
  portCoverSrc,
  rescanLibrary,
  restoreGamePreset,
  saveSettings,
  searchGameCovers,
  setGameCover,
  setGameHidden,
  setProfile,
  toggleFavorite,
} from './api';
import { sound } from './audio';
import { ConsoleIcon, CoverConsoleBadge, platformAccent } from './ConsoleBadge';
import {
  BiosSavesSection,
  EmuDeckSection,
  EmulatorsSection,
  SyncSection,
  formatBytes,
} from './EcosystemViews';
import { type DeckAction, useDeckControls } from './gamepad';
import { STRINGS } from './i18n';

type TabId =
  | 'home'
  | 'library'
  | 'favorites'
  | 'ports'
  | 'emulators'
  | 'emudeck'
  | 'sync'
  | 'bios'
  | 'updates'
  | 'tools'
  | 'settings';
type LibraryKindFilter = 'all' | 'ports' | 'emulators' | 'favorites';
const TABS: TabId[] = [
  'home',
  'library',
  'favorites',
  'ports',
  'emulators',
  'emudeck',
  'sync',
  'bios',
  'updates',
  'tools',
  'settings',
];

function monogram(title: string): string {
  const words = title.replace(/[^A-Za-z0-9 ]/g, '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return 'DL';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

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

const CoverGraphic = React.memo(function CoverGraphic({
  game,
  showPlayPill = false,
  onQuickPlay,
}: {
  game: GameItem;
  showPlayPill?: boolean;
  onQuickPlay?: (game: GameItem) => void;
}) {
  const [failed, setFailed] = useState(false);
  const [isPortrait, setIsPortrait] = useState(true);
  const src = coverSrc(game);
  const accent = platformAccent(game.platform, game.accent);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  return (
    <div className="cover-frame" style={{ ['--card-accent' as string]: accent }}>
      <CoverConsoleBadge platform={game.platform} />
      {game.favorite && (
        <span className="cover-fav-star" aria-label="Favorito">
          <Star size={13} fill="currentColor" />
        </span>
      )}
      {src && !failed ? (
        <>
          {!isPortrait && <img className="cover-img-bg" src={src} alt="" aria-hidden="true" loading="lazy" />}
          <img
            className={`cover-img ${isPortrait ? 'portrait' : ''}`}
            src={src}
            alt={game.name}
            loading="lazy"
            decoding="async"
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth && img.naturalHeight) {
                const ratio = img.naturalWidth / img.naturalHeight;
                setIsPortrait(ratio >= 0.54 && ratio <= 0.82);
              }
            }}
            onError={() => setFailed(true)}
          />
        </>
      ) : (
        <div className="cover-art-fallback">
          <span className="cover-monogram">{monogram(game.name)}</span>
        </div>
      )}
      {game.missing_label && (
        <span className="cover-missing-badge" title={game.missing_reason || game.missing_label}>
          <TriangleAlert size={11} /> {game.missing_label}
        </span>
      )}
      {showPlayPill && (
        <span
          className="cover-play-pill"
          role="button"
          tabIndex={-1}
          onClick={(e) => {
            if (onQuickPlay) {
              e.stopPropagation();
              onQuickPlay(game);
            }
          }}
        >
          <Play size={12} fill="currentColor" /> Play
        </span>
      )}
    </div>
  );
});

const PortCoverThumb = React.memo(function PortCoverThumb({
  title,
  platform,
  src,
}: {
  title: string;
  platform: string;
  src?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [isPortrait, setIsPortrait] = useState(true);
  const accent = platformAccent(platform);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  return (
    <div className="port-cover-thumb" style={{ ['--card-accent' as string]: accent }}>
      <CoverConsoleBadge platform={platform} />
      {src && !failed ? (
        <>
          {!isPortrait && <img className="cover-img-bg" src={src} alt="" aria-hidden="true" loading="lazy" />}
          <img
            className={`cover-img ${isPortrait ? 'portrait' : ''}`}
            src={src}
            alt={title}
            loading="lazy"
            decoding="async"
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth && img.naturalHeight) {
                const ratio = img.naturalWidth / img.naturalHeight;
                setIsPortrait(ratio >= 0.54 && ratio <= 0.84);
              }
            }}
            onError={() => setFailed(true)}
          />
        </>
      ) : (
        <div className="cover-art-fallback">
          <span className="cover-monogram" style={{ fontSize: '1.85rem' }}>{monogram(title)}</span>
        </div>
      )}
    </div>
  );
});

function ConsolePicker({
  value,
  options,
  allLabel,
  onChange,
}: {
  value: string;
  options: Array<{ name: string; count?: number }>;
  allLabel: string;
  onChange: (next: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener('mousedown', onDocClick);
    return () => window.removeEventListener('mousedown', onDocClick);
  }, [open]);

  const isAll = value === 'All';

  return (
    <div className="console-picker" ref={ref}>
      <button
        type="button"
        className={`console-picker-btn ${!isAll ? 'active' : ''}`}
        style={{ ['--picker-accent' as string]: isAll ? '#22d3ee' : platformAccent(value) }}
        onClick={() => {
          sound.navTick();
          setOpen((v) => !v);
        }}
        aria-expanded={open}
      >
        {!isAll && <ConsoleIcon platform={value} size={15} />}
        <span>{isAll ? allLabel : value}</span>
        <ChevronDown size={14} style={{ opacity: 0.72, transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 160ms ease' }} />
      </button>

      {open && (
        <div className="console-picker-menu" role="listbox">
          <button
            type="button"
            className={`console-picker-item ${isAll ? 'selected' : ''}`}
            onClick={() => {
              sound.togglePop(true);
              onChange('All');
              setOpen(false);
            }}
          >
            <span className="console-picker-item-left">
              <Gamepad2 size={15} />
              <span>{allLabel}</span>
            </span>
          </button>
          {options.map((opt) => (
            <button
              key={opt.name}
              type="button"
              className={`console-picker-item ${value === opt.name ? 'selected' : ''}`}
              style={{ ['--picker-accent' as string]: platformAccent(opt.name) }}
              onClick={() => {
                sound.togglePop(true);
                onChange(opt.name);
                setOpen(false);
              }}
            >
              <span className="console-picker-item-left">
                <span className="console-picker-icon" style={{ color: platformAccent(opt.name) }}>
                  <ConsoleIcon platform={opt.name} size={15} />
                </span>
                <span>{opt.name}</span>
              </span>
              {typeof opt.count === 'number' && <span className="console-picker-count">{opt.count}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [state, setState] = useState<AppState>(EMPTY_STATE);
  const [loading, setLoading] = useState(true);
  const [bridgeOffline, setBridgeOffline] = useState(false);
  const [sys, setSys] = useState<SystemStatus>({ battery_percent: null, charging: false, steam_deck: true, os: 'linux' });
  const [tab, setTab] = useState<TabId>('library');
  const [selectedGameId, setSelectedGameId] = useState<string | null>(null);
  const [focusedIndex, setFocusedIndex] = useState(-1);
  const [platformFilter, setPlatformFilter] = useState<string>('All');
  const [kindFilter, setKindFilter] = useState<LibraryKindFilter>('all');
  const [portFilter, setPortFilter] = useState<string>('Switch 2');
  const [search, setSearch] = useState('');
  const [catalog, setCatalog] = useState<CatalogPort[]>([]);
  const [catalogTotal, setCatalogTotal] = useState(0);
  const [catalogPlatforms, setCatalogPlatforms] = useState<string[]>([]);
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
  const searchRef = useRef<HTMLInputElement>(null);
  const toastTimer = useRef<number | null>(null);

  const prefs = state.preferences;
  const t = STRINGS[prefs.language || 'es'];

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(''), 2800);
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
    void (async () => {
      const res = await fetchCatalog(portFilter, tab === 'ports' ? search : '');
      if (active && res) {
        setCatalog(res.items);
        setCatalogTotal(res.total);
        if (res.platforms?.length) {
          setCatalogPlatforms(res.platforms);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [portFilter, search, tab]);

  const filteredLibrary = useMemo(() => {
    const q = search.trim().toLowerCase();
    return state.library.filter((g) => {
      if (kindFilter === 'ports' && g.kind !== 'port' && g.kind !== 'wiicompiled') return false;
      if (kindFilter === 'emulators' && g.kind !== 'emulated') return false;
      if (kindFilter === 'favorites' && !g.favorite) return false;
      if (platformFilter !== 'All' && g.platform !== platformFilter) return false;
      if (q && !g.name.toLowerCase().includes(q) && !g.platform.toLowerCase().includes(q)) return false;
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

  const activeList = tab === 'home' ? homeGames : filteredLibrary;

  useEffect(() => {
    if (focusedIndex >= activeList.length) {
      setFocusedIndex(activeList.length ? activeList.length - 1 : -1);
    }
  }, [activeList.length, focusedIndex]);

  const selectedGame = useMemo(
    () => state.library.find((g) => g.id === selectedGameId) || null,
    [state.library, selectedGameId]
  );

  const heroGame = selectedGame || (focusedIndex >= 0 ? activeList[focusedIndex] : homeGames[0]) || state.library[0];
  const ambientCover = selectedGame ? coverSrc(selectedGame) : tab === 'home' && heroGame ? coverSrc(heroGame) : undefined;
  const ambientColor = selectedGame
    ? platformAccent(selectedGame.platform, selectedGame.accent)
    : tab === 'home' && heroGame
      ? platformAccent(heroGame.platform, heroGame.accent)
      : '#3b82f6';

  const switchTab = useCallback((next: TabId) => {
    sound.tabWhoosh();
    setSelectedGameId(null);
    setFocusedIndex(-1);
    setTab(next);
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
      res.jobs.forEach((j) => {
        const key = j.repository.toLowerCase();
        map[key] = j;
        if (jobs[key]?.status === 'running' && j.status !== 'running') {
          finishedAny = true;
          showToast(`${j.name}: ${j.message}`);
        }
      });
      setJobs(map);
      if (finishedAny) {
        const [live, catRes] = await Promise.all([
          fetchState(),
          fetchCatalog(portFilter, tab === 'ports' ? search : ''),
        ]);
        if (live) setState(live);
        if (catRes) {
          setCatalog(catRes.items);
          setCatalogTotal(catRes.total);
        }
        if (selectedPort) {
          const freshPort = await fetchPortDetail(selectedPort.repository);
          if (freshPort) setSelectedPort(freshPort);
        }
      }
    }, 1200);
    return () => window.clearInterval(id);
  }, [jobs, portFilter, search, selectedPort, showToast, tab]);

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
              ? `${res.updated} portadas descargadas automáticamente.`
              : 'Todas las portadas posibles ya están actualizadas.'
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
        showToast(res?.error || 'No se pudo encolar en Steam');
      }
    },
    [showToast, t.inSteam, t.toastSteam]
  );

  const handleRescan = useCallback(async () => {
    sound.confirmChime();
    setScanning(true);
    try {
      const res = await rescanLibrary();
      if (res) {
        setState((prev) => ({ ...prev, library: res.library }));
        showToast(res.added > 0 ? `+${res.added} juegos detectados (${res.total} total)` : `Biblioteca actualizada (${res.total} juegos)`);
      }
    } finally {
      setScanning(false);
    }
  }, [showToast]);

  const handleInstallPort = useCallback(
    async (repository: string, displayName: string) => {
      sound.confirmChime();
      const job = await installPort(repository);
      if (job) {
        setJobs((prev) => ({ ...prev, [repository.toLowerCase()]: job }));
        showToast(`${displayName}: ${job.message}`);
      }
    },
    [showToast]
  );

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
          showToast(`Perfil aplicado: ${res.data.preset_name} (${res.data.changes} ajustes)`);
          const fresh = await fetchGameDetail(game.id);
          if (fresh) setDetail(fresh);
        } else {
          sound.errorBuzz();
          showToast(res.error || 'No se pudo aplicar este perfil.');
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
        showToast('Ajustes originales restaurados.');
        const fresh = await fetchGameDetail(game.id);
        if (fresh) setDetail(fresh);
      } else {
        sound.errorBuzz();
        showToast(res.error || 'No se pudieron restaurar los ajustes.');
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
          if (!res.data.items.length) showToast('No se encontraron carátulas en línea.');
        } else {
          showToast(res.error || 'Error buscando carátulas.');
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
        showToast('Carátula actualizada.');
      } else {
        sound.errorBuzz();
        showToast(res.error || 'No se pudo descargar esa carátula.');
      }
    },
    [showToast]
  );

  const handleOpenFolder = useCallback(
    async (game: GameItem) => {
      sound.confirmChime();
      const res = await openGameFolder(game.id);
      if (res.ok) {
        showToast('Carpeta abierta.');
      } else {
        sound.errorBuzz();
        showToast(res.error || 'No se encontró la carpeta del juego.');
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
        showToast('Juego ocultado de la biblioteca (podés restaurarlo en Herramientas).');
      }
    },
    [showToast]
  );

  const favoriteGames = useMemo(() => {
    const q = search.trim().toLowerCase();
    return state.library.filter((g) => g.favorite && (!q || g.name.toLowerCase().includes(q) || g.platform.toLowerCase().includes(q)));
  }, [state.library, search]);

  const sidebarVisible = prefs.sidebar_visible !== false && prefs.nav_layout !== 'topbar';

  const toggleSidebar = useCallback(() => {
    const next = !sidebarVisible;
    void updatePref({ sidebar_visible: next, nav_layout: next ? 'sidebar' : 'topbar' });
  }, [sidebarVisible, updatePref]);

  const handleDeckAction = useCallback(
    (action: DeckAction) => {
      if (action === 'toggleSidebar') {
        toggleSidebar();
        return;
      }
      if (action === 'tabPrev' || action === 'tabNext') {
        const idx = TABS.indexOf(tab);
        const next = TABS[(idx + (action === 'tabNext' ? 1 : TABS.length - 1)) % TABS.length];
        setSelectedPort(null);
        setSelectedUpdate(null);
        switchTab(next);
        return;
      }
      if (action === 'search') {
        sound.confirmChime();
        searchRef.current?.focus();
        return;
      }
      if (selectedGame) {
        if (action === 'back') {
          sound.backSwoop();
          setSelectedGameId(null);
        } else if (action === 'confirm') {
          void handlePlay(selectedGame);
        } else if (action === 'options') {
          const order: GameItem['profile'][] = ['balanced', 'performance', 'quality'];
          const next = order[(order.indexOf(selectedGame.profile) + 1) % order.length];
          void handleProfile(selectedGame, next);
        }
        return;
      }
      if (tab === 'library' || tab === 'home' || tab === 'favorites') {
        const list = tab === 'favorites' ? favoriteGames : activeList;
        if (action === 'right' && list.length) {
          sound.navTick();
          setFocusedIndex((i) => (i < 0 ? 0 : (i + 1) % list.length));
        } else if (action === 'left' && list.length) {
          sound.navTick();
          setFocusedIndex((i) => (i <= 0 ? list.length - 1 : i - 1));
        } else if (action === 'confirm' && focusedIndex >= 0 && list[focusedIndex]) {
          sound.confirmChime();
          setSelectedGameId(list[focusedIndex].id);
        } else if (action === 'options' && focusedIndex >= 0 && list[focusedIndex]) {
          void handleFavorite(list[focusedIndex]);
        }
      }
    },
    [activeList, favoriteGames, focusedIndex, handleFavorite, handlePlay, handleProfile, selectedGame, switchTab, tab, toggleSidebar]
  );

  useDeckControls(handleDeckAction);

  const libraryPlatformOptions = useMemo(() => {
    const counts = new Map<string, number>();
    state.library.forEach((g) => counts.set(g.platform, (counts.get(g.platform) || 0) + 1));
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([name, count]) => ({ name, count }));
  }, [state.library]);

  const portPlatformOptions = useMemo(() => {
    const priority = ['Switch 2', 'Xbox Series', 'Switch', 'PlayStation 2', 'PlayStation', 'Nintendo 64', 'Wii U', 'Xbox 360', 'Game Boy Advance', 'Super Nintendo', 'Arcade'];
    const all = Array.from(new Set([...priority, ...catalogPlatforms])).filter((p) => p && p !== 'All');
    return all.map((name) => ({ name }));
  }, [catalogPlatforms]);

  const inSteamCount = useMemo(() => state.library.filter((g) => g.in_steam).length, [state.library]);
  const platformCount = useMemo(() => new Set(state.library.map((g) => g.platform)).size, [state.library]);
  const missingCoversCount = useMemo(() => state.library.filter((g) => !g.cover_path && !g.cover_url).length, [state.library]);
  const updateItems: UpdateItem[] = state.updates_items || [];
  const primaryVolume = (ecosystem?.storage || state.storage || [])[0];
  const secondaryVolume = (ecosystem?.storage || state.storage || [])[1];

  const sectionTitleMap: Record<TabId, string> = {
    home: t.navHome,
    library: t.navLibrary,
    favorites: 'Favoritos',
    ports: t.navPorts,
    emulators: 'Emuladores',
    emudeck: 'EmuDeck / ES-DE',
    sync: t.navSync,
    bios: 'BIOS y Partidas',
    updates: t.navUpdates,
    tools: t.navTools,
    settings: t.navSettings,
  };

  const sidebarGroups: Array<{
    group: string;
    items: Array<{ id: TabId; label: string; icon: React.ReactNode; badge?: number; accentBadge?: boolean }>;
  }> = [
    {
      group: 'Biblioteca',
      items: [
        { id: 'home', label: t.navHome, icon: <Home size={16} /> },
        { id: 'library', label: t.navLibrary, icon: <Library size={16} />, badge: state.library.length || undefined },
        { id: 'favorites', label: 'Favoritos', icon: <Star size={16} />, badge: favoriteGames.length || undefined },
        { id: 'ports', label: t.navPorts, icon: <Compass size={16} />, badge: state.catalog_count || undefined },
        { id: 'emulators', label: 'Emuladores', icon: <Cpu size={16} /> },
      ],
    },
    {
      group: 'Ecosistema',
      items: [
        { id: 'emudeck', label: 'EmuDeck / ES-DE', icon: <Layers size={16} /> },
        { id: 'sync', label: t.navSync, icon: <ArrowLeftRight size={16} /> },
        { id: 'bios', label: 'BIOS y Partidas', icon: <Save size={16} /> },
      ],
    },
    {
      group: 'Sistema',
      items: [
        { id: 'updates', label: t.navUpdates, icon: <Download size={16} />, badge: updateItems.length || undefined, accentBadge: true },
        { id: 'tools', label: t.navTools, icon: <Wrench size={16} /> },
        { id: 'settings', label: t.navSettings, icon: <Settings size={16} /> },
      ],
    },
  ];

  return (
    <div
      className={`deck-shell ${sidebarVisible ? '' : 'sidebar-hidden'}`}
      data-theme={prefs.theme}
      data-animations={prefs.animations ? 'true' : 'false'}
      style={{ ['--ambient' as string]: ambientColor }}
    >
      {ambientCover && (
        <div
          className="ambient-cover-blur"
          style={{ backgroundImage: `url("${ambientCover}")` }}
          aria-hidden="true"
        />
      )}

      {/* LEFT SIDEBAR NAVIGATION (collapsible) */}
      {sidebarVisible && (
        <aside className="deck-sidebar" aria-label="Secciones de Deck Library">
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
              title="Ocultar barra lateral (SELECT / F2)"
              aria-label="Ocultar barra lateral"
              onClick={toggleSidebar}
            >
              <PanelLeftClose size={16} />
            </button>
          </div>

          <nav className="sidebar-nav">
            {sidebarGroups.map((grp) => (
              <div key={grp.group} className="sidebar-group">
                <div className="sidebar-group-label">{grp.group}</div>
                {grp.items.map((item) => {
                  const isActive = !selectedGame && tab === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`sidebar-item ${isActive ? 'active' : ''}`}
                      onClick={() => switchTab(item.id)}
                    >
                      <span className="sidebar-item-left">
                        {item.icon}
                        <span>{item.label}</span>
                      </span>
                      {typeof item.badge === 'number' && item.badge > 0 && (
                        <span className={item.accentBadge ? 'nav-badge' : 'sidebar-count'}>
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>

          <div className="sidebar-footer">
            {primaryVolume && (
              <button
                type="button"
                className={`sidebar-storage ${primaryVolume.low_space ? 'warn' : ''}`}
                onClick={() => switchTab('emudeck')}
                title={`${primaryVolume.label}: ${formatBytes(primaryVolume.free_bytes)} libres`}
              >
                <div className="sidebar-storage-head">
                  <span><HardDrive size={12} /> NVMe</span>
                  <strong>{formatBytes(primaryVolume.free_bytes)}</strong>
                </div>
                <div className="sidebar-storage-bar">
                  <div style={{ width: `${Math.min(100, primaryVolume.used_percent)}%` }} />
                </div>
                {secondaryVolume && (
                  <div className="sidebar-storage-sub">
                    <span>SD</span>
                    <span>{formatBytes(secondaryVolume.free_bytes)} libres</span>
                  </div>
                )}
              </button>
            )}
          </div>
        </aside>
      )}

      {/* RIGHT CONTENT COLUMN */}
      <div className="deck-content-col">
        {/* TOP BAR */}
        {!selectedGame ? (
          <header className="top-bar">
            {sidebarVisible ? (
              <div className="top-section-heading">
                <button
                  type="button"
                  className="sidebar-collapse-btn"
                  title="Ocultar barra lateral (SELECT / F2)"
                  aria-label="Ocultar barra lateral"
                  onClick={toggleSidebar}
                >
                  <PanelLeftClose size={16} />
                </button>
                <span className="top-section-title">{sectionTitleMap[tab]}</span>
                {ecosystem?.emudeck?.installed && (
                  <span className="top-eco-chip" onClick={() => switchTab('emudeck')}>
                    EmuDeck{ecosystem.esde?.installed ? ' + ES-DE' : ''}
                  </span>
                )}
              </div>
            ) : (
              <div className="topbar-compact-left">
                <button
                  type="button"
                  className="sidebar-collapse-btn"
                  title="Mostrar barra lateral (SELECT / F2)"
                  aria-label="Mostrar barra lateral"
                  onClick={toggleSidebar}
                >
                  <PanelLeftOpen size={16} />
                </button>
                <div className="brand-icon" style={{ width: 30, height: 30 }}>
                  <img src="./app-icon.png" alt="Deck Library" />
                </div>
                <nav className="nav-pill-bar compact-scroll" aria-label="Navegación principal">
                  <button
                    type="button"
                    className="bumper-nav-btn"
                    title="Sección anterior (L1)"
                    onClick={() => handleDeckAction('tabPrev')}
                  >
                    L1
                  </button>
                  {TABS.map((id) => (
                    <button
                      key={id}
                      type="button"
                      className={`nav-tab compact ${tab === id ? 'active' : ''}`}
                      onClick={() => switchTab(id)}
                    >
                      <span>{sectionTitleMap[id]}</span>
                      {id === 'updates' && updateItems.length > 0 && (
                        <span className="nav-badge">{updateItems.length}</span>
                      )}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="bumper-nav-btn"
                    title="Siguiente sección (R1)"
                    onClick={() => handleDeckAction('tabNext')}
                  >
                    R1
                  </button>
                </nav>
              </div>
            )}

            <div className="top-right">
              <label className="search-pill">
                <Search size={15} />
                <input
                  ref={searchRef}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={t.searchPlaceholder}
                  aria-label={t.searchPlaceholder}
                />
              </label>
              <div className="status-cluster">
                <Wifi size={15} />
                <span className="status-battery">
                  {sys.charging ? <BatteryCharging size={16} /> : <BatteryMedium size={16} />}
                  {sys.battery_percent ?? 84}%
                </span>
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
                onClick={() => {
                  sound.backSwoop();
                  setSelectedGameId(null);
                }}
              >
                <ChevronLeft size={16} /> {t.backToLibrary}
              </button>
              <span className="detail-breadcrumb">DECK LIBRARY · {t.gameDetails}</span>
            </div>
            <div className="status-cluster">
              <Wifi size={15} />
              <span className="status-battery">
                {sys.charging ? <BatteryCharging size={16} /> : <BatteryMedium size={16} />}
                {sys.battery_percent ?? 84}%
              </span>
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
                <p className="detail-subtitle">
                  {selectedGame.note || `${selectedGame.kind === 'port' ? t.nativePort : selectedGame.platform}`}
                </p>

                {selectedGame.missing_label && (
                  <div className="missing-callout" role="status">
                    <TriangleAlert size={16} />
                    <div>
                      <strong>{selectedGame.missing_label}</strong>
                      {selectedGame.missing_reason && <span> · {selectedGame.missing_reason}</span>}
                    </div>
                  </div>
                )}

                <div className="action-row">
                  <button
                    type="button"
                    className="btn-tactile btn-play-glow"
                    onClick={() => void handlePlay(selectedGame)}
                  >
                    <Play size={18} fill="currentColor" /> {t.play}
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    onClick={() => void handleAddToSteam(selectedGame)}
                  >
                    <Gamepad2 size={17} /> {selectedGame.in_steam ? t.inSteam : t.addToSteam}
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    onClick={() => void handleSearchCovers(selectedGame)}
                  >
                    <Image size={16} /> Carátula
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    onClick={() => void handleOpenFolder(selectedGame)}
                  >
                    <FolderOpen size={16} /> Carpeta
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    title="Ocultar de la biblioteca"
                    onClick={() => void handleHideGame(selectedGame)}
                  >
                    <EyeOff size={16} />
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    title="Favorito"
                    onClick={() => void handleFavorite(selectedGame)}
                  >
                    <Star size={16} fill={selectedGame.favorite ? '#fbbf24' : 'none'} color={selectedGame.favorite ? '#fbbf24' : 'currentColor'} />
                  </button>
                </div>

                <div className="tech-tags">
                  {selectedGame.tags.map((tag) => (
                    <span
                      key={tag}
                      className={`tech-tag ${tag.toLowerCase().includes('verific') ? 'verified' : ''}`}
                    >
                      {tag.toLowerCase().includes('verific') && <CheckCircle2 size={13} />}
                      {tag}
                    </span>
                  ))}
                  {detail?.adapter && (
                    <span className="tech-tag">Adaptador: {detail.adapter}</span>
                  )}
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

            {coverPickerOpen && (
              <div className="glass-panel">
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                  <strong>Elegir carátula para {selectedGame.name}</strong>
                  <button type="button" className="console-picker-btn" onClick={() => setCoverPickerOpen(false)}>
                    <X size={14} /> Cerrar
                  </button>
                </div>
                {coverSearching ? (
                  <p style={{ margin: 0, color: 'var(--dim)' }}>Buscando portadas en Libretro / Wikipedia / SteamGridDB…</p>
                ) : coverCandidates.length > 0 ? (
                  <div className="cover-picker-grid">
                    {coverCandidates.map((cand) => (
                      <button
                        key={cand.url}
                        type="button"
                        className="cover-candidate-card"
                        onClick={() => void handlePickCover(selectedGame, cand)}
                      >
                        <img src={cand.url} alt={cand.title} loading="lazy" />
                        <span>{cand.provider}</span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <p style={{ margin: 0, color: 'var(--dim)' }}>No se encontraron carátulas para este título.</p>
                )}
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
                    <RotateCcw size={14} /> Restaurar ajustes anteriores
                  </button>
                )}
              </div>

              {detailLoading ? (
                <p style={{ margin: 0, color: 'var(--dim)' }}>Cargando perfiles compatibles…</p>
              ) : detail && detail.presets.length > 0 ? (
                <div className="profiles-grid">
                  {detail.presets.map((p) => {
                    const low = p.name.toLowerCase();
                    const icon = low.includes('rendimiento') || low.includes('performance')
                      ? <Zap size={20} color="#2dd4bf" />
                      : low.includes('calidad') || low.includes('quality')
                        ? <Sparkles size={20} color="#fbbf24" />
                        : <Leaf size={20} color="#34d399" />;
                    const busy = applyingPresetId === p.id;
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
                            <strong>{p.name}</strong>
                            {p.applied && <span className="active-pill">{t.activeBadge}</span>}
                          </span>
                          <span>
                            {busy
                              ? 'Aplicando perfil…'
                              : p.preview_error
                                ? p.preview_error
                                : p.objective || `${p.changes_count} ajustes listos para aplicar`}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <div className="glass-panel" style={{ padding: '14px 18px' }}>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>
                    Este juego aún no tiene perfiles automáticos en el catálogo ({detail?.adapter || 'sin adaptador'}). Podés lanzarlo directo o gestionar sus archivos desde Carpeta.
                  </p>
                </div>
              )}
            </div>

            {detail && detail.diagnostics.length > 0 && (
              <div className="glass-panel" style={{ padding: '14px 18px' }}>
                <strong style={{ fontSize: '0.86rem', fontFamily: 'var(--font-display)' }}>Diagnóstico rápido</strong>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {detail.diagnostics.map((d, idx) => (
                    <span key={idx} style={{ fontSize: '0.8rem', color: d.ok ? '#86efac' : '#fca5a5', wordBreak: 'break-all' }}>
                      {d.ok ? '✓' : '✗'} {d.text}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </section>
        ) : bridgeOffline ? (
          <section className="page-enter" key="offline">
            <div className="glass-panel" style={{ maxWidth: 620, margin: '48px auto', alignItems: 'flex-start' }}>
              <h2 style={{ margin: 0, fontFamily: 'var(--font-display)' }}>No se pudo conectar con tu biblioteca local</h2>
              <p style={{ margin: 0, color: 'var(--dim)', lineHeight: 1.5 }}>
                El servicio local de Deck Library no respondió. Probá reintentar o abrir el modo clásico (GTK).
              </p>
              <div className="action-row">
                <button type="button" className="btn-tactile btn-accent-glow" onClick={() => void loadLiveState()}>
                  <RefreshCw size={16} /> Reintentar
                </button>
                <button type="button" className="btn-tactile" onClick={() => void openClassicGtk()}>
                  <Wrench size={15} /> {t.openClassic}
                </button>
              </div>
            </div>
          </section>
        ) : loading ? (
          <section className="page-enter" key="loading">
            <div className="glass-panel" style={{ maxWidth: 420, margin: '72px auto', alignItems: 'center', textAlign: 'center' }}>
              <RefreshCw size={24} color="#22d3ee" />
              <strong>Cargando tu biblioteca de Steam Deck…</strong>
            </div>
          </section>
        ) : tab === 'home' ? (
          <section className="page-enter" key="home">
            <div className="home-hero">
              <div>
                <div className="home-eyebrow">
                  {heroGame && <ConsoleIcon platform={heroGame.platform} size={14} />}
                  <span>{heroGame ? heroGame.platform : t.homeHeroEyebrow}</span>
                </div>
                <h1>{heroGame?.name || 'Deck Library'}</h1>
                <p>{heroGame?.note || `${state.library.length} juegos gestionados en tu Steam Deck.`}</p>
                <div className="action-row">
                  {heroGame && (
                    <button
                      type="button"
                      className="btn-tactile btn-play-glow"
                      onClick={() => void handlePlay(heroGame)}
                    >
                      <Play size={18} fill="currentColor" /> {t.play}
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-tactile btn-accent-glow"
                    onClick={() => switchTab('ports')}
                  >
                    <Compass size={17} /> {t.homeExploreAll}
                  </button>
                </div>
              </div>
              <div className="stat-tiles">
                <div className="stat-tile">
                  <strong style={{ color: '#22c55e' }}>{state.library.length}</strong>
                  <span>En biblioteca</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#38bdf8' }}>{inSteamCount}</strong>
                  <span>En Steam</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#f59e0b' }}>{platformCount}</strong>
                  <span>Plataformas</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#f43f5e' }}>{state.catalog_count}</strong>
                  <span>Catálogo ports</span>
                </div>
              </div>
            </div>

            <div className="section-head" style={{ marginBottom: 10 }}>
              <div>
                <h1 style={{ fontSize: '1.22rem' }}>{t.homeContinue}</h1>
              </div>
            </div>
            <div className="cover-grid">
              {homeGames.slice(0, 6).map((game, i) => (
                <button
                  key={game.id}
                  type="button"
                  className={`game-card ${i === focusedIndex ? 'focused' : ''}`}
                  onClick={() => {
                    sound.confirmChime();
                    setSelectedGameId(game.id);
                  }}
                >
                  <CoverGraphic game={game} showPlayPill onQuickPlay={(g) => void handlePlay(g)} />
                  <div className="card-meta">
                    <strong>{game.name}</strong>
                    <span>{game.kind === 'port' ? t.nativePort : game.platform}</span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        ) : tab === 'library' ? (
          <section className="page-enter" key="library">
            <div className="toolbar-strip">
              <div className="toolbar-left">
                <div className="segment-group" role="tablist" aria-label="Tipo de contenido">
                  {(
                    [
                      ['all', 'Todos'],
                      ['ports', 'Ports'],
                      ['emulators', 'Emuladores'],
                      ['favorites', 'Favoritos'],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      className={`segment-btn ${kindFilter === id ? 'active' : ''}`}
                      onClick={() => {
                        sound.togglePop(true);
                        setKindFilter(id);
                        setFocusedIndex(-1);
                      }}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <ConsolePicker
                  value={platformFilter}
                  options={libraryPlatformOptions}
                  allLabel="Todas las consolas"
                  onChange={(plat) => {
                    setPlatformFilter(plat);
                    setFocusedIndex(-1);
                  }}
                />
              </div>

              <div className="toolbar-right">
                <span className="toolbar-count">{filteredLibrary.length} juegos</span>
                {missingCoversCount > 0 && (
                  <button
                    type="button"
                    className="console-picker-btn"
                    disabled={autofillingCovers}
                    onClick={() => void handleAutofillCovers(false)}
                  >
                    <Image size={14} />
                    <span>{autofillingCovers ? 'Buscando…' : `Completar portadas (${missingCoversCount})`}</span>
                  </button>
                )}
                <button
                  type="button"
                  className="console-picker-btn"
                  disabled={scanning}
                  onClick={() => void handleRescan()}
                >
                  <RefreshCw size={14} />
                  <span>{scanning ? 'Escaneando…' : t.rescanLibrary}</span>
                </button>
              </div>
            </div>

            <div className="cover-grid">
              {filteredLibrary.map((game, i) => (
                <button
                  key={game.id}
                  type="button"
                  className={`game-card ${i === focusedIndex ? 'focused' : ''}`}
                  onClick={() => {
                    sound.confirmChime();
                    setSelectedGameId(game.id);
                  }}
                >
                  <CoverGraphic game={game} showPlayPill onQuickPlay={(g) => void handlePlay(g)} />
                  <div className="card-meta">
                    <strong>{game.name}</strong>
                    <span>{game.kind === 'port' ? t.nativePort : game.platform}</span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        ) : tab === 'ports' ? (
          <section className="page-enter" key="ports">
            <div className="toolbar-strip">
              <div className="toolbar-left">
                <div className="segment-group">
                  <button
                    type="button"
                    className={`segment-btn ${portFilter === 'Switch 2' ? 'active' : ''}`}
                    onClick={() => {
                      sound.togglePop(true);
                      setPortFilter('Switch 2');
                    }}
                  >
                    <ConsoleIcon platform="Switch 2" size={14} />
                    <span>Switch 2</span>
                  </button>
                  <button
                    type="button"
                    className={`segment-btn ${portFilter === 'All' ? 'active' : ''}`}
                    onClick={() => {
                      sound.togglePop(true);
                      setPortFilter('All');
                    }}
                  >
                    <span>Todos</span>
                  </button>
                </div>

                <ConsolePicker
                  value={portFilter}
                  options={portPlatformOptions}
                  allLabel="Elegir consola"
                  onChange={(plat) => setPortFilter(plat)}
                />
              </div>

              <div className="toolbar-right">
                <span className="toolbar-count">{catalogTotal || catalog.length} ports</span>
              </div>
            </div>

            <div className="ports-grid">
              {catalog.map((port) => {
                const col = platformAccent(port.platform);
                const repoUrl = port.repository.startsWith('web/longshot')
                  ? 'https://git.magicbean.dev/MagicBeanDev/Longshot'
                  : `https://github.com/${port.repository}`;
                const displayName = port.game_title || port.name;
                const job = jobs[port.repository.toLowerCase()];
                return (
                  <article
                    key={port.repository}
                    className="port-card-rich clickable"
                    style={{ ['--card-accent' as string]: col }}
                    onClick={() => void handleOpenPortDetail(port)}
                  >
                    <PortCoverThumb
                      title={displayName}
                      platform={port.platform}
                      src={portCoverSrc(port)}
                    />
                    <div className="port-card-body">
                      <div className="port-card-top">
                        <span className="port-platform-label">
                          <ConsoleIcon platform={port.platform} size={14} />
                          <span>{port.platform}</span>
                        </span>
                        <span className="pill-glass" style={{ padding: '3px 8px', fontSize: '0.68rem' }}>
                          {(port.supported_os || ['linux', 'windows']).join(' · ')}
                        </span>
                      </div>
                      <h3>{displayName}</h3>
                      <p>{port.note || port.description || port.name}</p>
                      <div className="port-card-foot">
                        <span className="repo-code">{job?.message || port.repository}</span>
                        <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                          {port.installed ? (
                            <span className="pill-glass" style={{ padding: '5px 10px', fontSize: '0.72rem', color: '#86efac' }}>
                              {t.installedBadge}
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="btn-tactile btn-play-glow"
                              style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                              disabled={job?.status === 'running'}
                              onClick={(e) => {
                                e.stopPropagation();
                                void handleInstallPort(port.repository, displayName);
                              }}
                            >
                              <Download size={13} /> {job?.status === 'running' ? '…' : t.installPort}
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn-tactile"
                            style={{ height: 32, padding: '0 10px', fontSize: '0.76rem' }}
                            onClick={(e) => {
                              e.stopPropagation();
                              sound.confirmChime();
                              void openExternal(repoUrl);
                            }}
                          >
                            <ExternalLink size={13} />
                          </button>
                        </div>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        ) : tab === 'favorites' ? (
          <section className="page-enter" key="favorites">
            <div className="section-head">
              <div>
                <h1>Favoritos</h1>
                <p>Acceso directo a tus juegos y ports marcados con estrella.</p>
              </div>
              <span className="toolbar-count">{favoriteGames.length} favoritos</span>
            </div>
            {favoriteGames.length > 0 ? (
              <div className="cover-grid">
                {favoriteGames.map((game) => (
                  <button
                    key={game.id}
                    type="button"
                    className="game-card"
                    onClick={() => {
                      sound.confirmChime();
                      setSelectedGameId(game.id);
                    }}
                  >
                    <CoverGraphic game={game} showPlayPill onQuickPlay={(g) => void handlePlay(g)} />
                    <div className="card-meta">
                      <strong>{game.name}</strong>
                      <span>{game.kind === 'port' ? t.nativePort : game.platform}</span>
                    </div>
                  </button>
                ))}
              </div>
            ) : (
              <div className="glass-panel">
                <p style={{ margin: 0, color: 'var(--dim)' }}>
                  Todavía no marcaste ningún favorito. Abrí un juego en Biblioteca y tocá la estrella para fijarlo acá.
                </p>
              </div>
            )}
          </section>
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
            onSyncChange={(next) => setState((prev) => ({ ...prev, sync: next }))}
            onEcosystemChange={setEcosystem}
            showToast={showToast}
          />
        ) : tab === 'tools' ? (
          <section className="page-enter" key="tools">
            <div className="section-head">
              <div>
                <h1>{t.toolsTitle}</h1>
              </div>
            </div>
            <div className="glass-panel" style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
                    <Image size={18} color="#22d3ee" />
                    <strong>Portadas automáticas (2:3 verticales)</strong>
                  </div>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>
                    Descarga portadas faltantes y corrige carátulas apaisadas o de baja resolución usando SteamGridDB y Libretro.
                  </p>
                </div>
                <button
                  type="button"
                  className="btn-tactile btn-accent-glow"
                  disabled={autofillingCovers}
                  onClick={() => void handleAutofillCovers(true)}
                >
                  <Image size={15} /> {autofillingCovers ? 'Descargando portadas…' : 'Completar y normalizar portadas'}
                </button>
              </div>
            </div>
            <div className="glass-panel" style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
                    <Wrench size={18} color="#22d3ee" />
                    <strong>Temas e interfaz (volver a versiones anteriores)</strong>
                  </div>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>
                    Elegí en cualquier momento entre el diseño moderno con barra lateral, la barra superior flotante o la interfaz clásica Legacy (GTK). Todos comparten tu biblioteca y ajustes.
                  </p>
                </div>
                <div className="action-row">
                  <button
                    type="button"
                    className={`btn-tactile ${sidebarVisible ? 'btn-accent-glow' : ''}`}
                    onClick={() => void updatePref({ sidebar_visible: true, nav_layout: 'sidebar' })}
                  >
                    <PanelLeftOpen size={15} /> Barra lateral
                  </button>
                  <button
                    type="button"
                    className={`btn-tactile ${!sidebarVisible ? 'btn-accent-glow' : ''}`}
                    onClick={() => void updatePref({ sidebar_visible: false, nav_layout: 'topbar' })}
                  >
                    <PanelLeftClose size={15} /> Barra superior
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
                    onClick={async () => {
                      sound.confirmChime();
                      showToast('Cambiando al tema legacy…');
                      await openClassicGtk();
                    }}
                  >
                    <RotateCcw size={15} /> Tema Legacy (GTK)
                  </button>
                </div>
              </div>
            </div>

            {hiddenGames.length > 0 && (
              <div className="glass-panel" style={{ marginBottom: 16 }}>
                <strong style={{ fontFamily: 'var(--font-display)' }}>Juegos ocultos ({hiddenGames.length})</strong>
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
                            showToast(`${hg.name} restaurado en la biblioteca.`);
                          }
                        }}
                      >
                        <RotateCcw size={13} /> Restaurar
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
            <h3 style={{ margin: '0 0 12px', fontFamily: 'var(--font-display)' }}>{t.toolsSwitch2}</h3>
            <div className="ports-grid">
              {state.switch2_emulators.emulators.map((emu) => (
                <article key={emu.name} className="port-card" style={{ ['--card-accent' as string]: '#e60012' }}>
                  <h3>{emu.name}</h3>
                  <p>{prefs.language === 'en' && emu.note_en ? emu.note_en : emu.note}</p>
                  <div className="port-card-foot">
                    <span className="repo-code">{emu.systems.join(' · ')}</span>
                    <button
                      type="button"
                      className="btn-tactile"
                      style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                      onClick={() => {
                        sound.confirmChime();
                        void openExternal(emu.url);
                      }}
                    >
                      <ExternalLink size={13} /> GitHub
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </section>
        ) : tab === 'updates' ? (
          <section className="page-enter" key="updates">
            <div className="section-head">
              <div>
                <h1>{t.updatesTitle}</h1>
                <p>Actualizaciones reales de tus ports instalados y de Deck Library.</p>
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
                      showToast(res.count > 0 ? `${res.count} actualizaciones de ports disponibles` : t.updatesEmpty);
                    }
                  } finally {
                    setCheckingUpdates(false);
                  }
                }}
              >
                <RefreshCw size={15} /> {checkingUpdates ? 'Comprobando…' : t.checkUpdates}
              </button>
            </div>
            <div className="glass-panel">
              {updateItems.length > 0 ? (
                <div className="ports-grid">
                  {updateItems.map((item) => {
                    const job = item.repository ? jobs[item.repository.toLowerCase()] : undefined;
                    const cover = artPathSrc(item.cover_path);
                    const plat = item.kind === 'wii' ? 'Wii' : item.kind === 'app' ? 'Linux' : 'PC';
                    return (
                      <article
                        key={item.id}
                        className="port-card-rich clickable"
                        style={{ ['--card-accent' as string]: '#38bdf8' }}
                        onClick={() => void handleOpenUpdateDetail(item)}
                      >
                        <PortCoverThumb title={item.name} platform={plat} src={cover} />
                        <div className="port-card-body">
                          <div className="port-card-top">
                            <span className="pill-glass" style={{ padding: '4px 9px', fontSize: '0.72rem' }}>
                              {item.installed || 'Instalado'} <ArrowRight size={11} /> <strong style={{ color: '#4ade80' }}>{item.latest}</strong>
                            </span>
                            <span className="pill-glass" style={{ padding: '3px 8px', fontSize: '0.68rem', textTransform: 'uppercase' }}>
                              {item.kind === 'wii' ? 'WiiCompiled' : item.kind === 'app' ? 'Deck Library' : 'Port'}
                            </span>
                          </div>
                          <h3>{item.name}</h3>
                          <p>{item.notes || item.label}</p>
                          <div className="port-card-foot">
                            <span className="repo-code">{job?.message || 'Tocá para ver changelog completo'}</span>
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
                                  <Download size={13} /> {job?.status === 'running' ? 'Actualizando…' : 'Actualizar'}
                                </button>
                              ) : item.kind === 'wii' ? (
                                <button
                                  type="button"
                                  className="btn-tactile btn-accent-glow"
                                  style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                                  onClick={async (e) => {
                                    e.stopPropagation();
                                    sound.confirmChime();
                                    await openClassicGtk();
                                    showToast('Abriendo asistente de actualización WiiCompiled…');
                                  }}
                                >
                                  <Wrench size={13} /> Asistente
                                </button>
                              ) : null}
                              {item.page && (
                                <button
                                  type="button"
                                  className="btn-tactile"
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
            <div className="section-head">
              <div>
                <h1>{t.settingsTitle}</h1>
              </div>
            </div>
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
                        {th === 'dark' ? 'Oscuro' : 'Claro'}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="setting-row">
                  <div>
                    <strong>Diseño de interfaz / Temas anteriores</strong>
                    <div style={{ fontSize: '0.78rem', color: 'var(--dim)', marginTop: 2 }}>
                      Alterná entre barra lateral, barra superior (sin barra izquierda) o volver al tema Legacy GTK.
                    </div>
                  </div>
                  <div className="segment-group">
                    <button
                      type="button"
                      className={`segment-btn ${sidebarVisible ? 'active' : ''}`}
                      onClick={() => void updatePref({ sidebar_visible: true, nav_layout: 'sidebar' })}
                    >
                      Barra lateral
                    </button>
                    <button
                      type="button"
                      className={`segment-btn ${!sidebarVisible ? 'active' : ''}`}
                      onClick={() => void updatePref({ sidebar_visible: false, nav_layout: 'topbar' })}
                    >
                      Barra superior
                    </button>
                    <button
                      type="button"
                      className="segment-btn"
                      onClick={async () => {
                        sound.confirmChime();
                        showToast('Cambiando al tema legacy…');
                        await openClassicGtk();
                      }}
                    >
                      Legacy GTK
                    </button>
                  </div>
                </div>
              </div>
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
                <span className="hint-item"><span className="btn-glyph a">A</span> {t.launchHint}</span>
                <span className="hint-item"><span className="btn-glyph x">X</span> {t.switchProfileHint}</span>
                <span className="hint-item"><span className="btn-glyph y">Y</span> {t.portOptionsHint}</span>
                <span className="hint-item"><span className="btn-glyph b">B</span> {t.backHint}</span>
              </>
            ) : (
              <>
                <span className="hint-item"><span className="btn-glyph a">A</span> {t.selectHint}</span>
                <span className="hint-item"><span className="btn-glyph x">X</span> {t.searchHint}</span>
                <span className="hint-item"><span className="btn-glyph y">Y</span> {t.optionsHint}</span>
                <span className="hint-item"><span className="btn-glyph bumper">L1 / R1</span> {t.tabsHint}</span>
                <span className="hint-item"><span className="btn-glyph bumper">SELECT</span> Barra</span>
                <span className="hint-item"><span className="btn-glyph b">B</span> {t.backHint}</span>
              </>
            )}
          </div>
          <div className="deckstop-pill">
            {state.sync.paired ? (
              <>
                <span className={`live-dot ${state.sync.online ? '' : 'offline'}`} />
                <span>{state.sync.online ? t.deckstopOnline : t.deckstopOffline}</span>
              </>
            ) : (
              <span style={{ color: 'var(--dim)' }}>Deck Library · {state.library.length} juegos</span>
            )}
          </div>
        </div>
      </footer>
      </div>

      {/* PORT DETAIL MODAL */}
      {selectedPort && (
        <div className="modal-backdrop" onClick={() => setSelectedPort(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <span className="port-platform-label">
                <ConsoleIcon platform={selectedPort.platform} size={16} />
                <span>{selectedPort.platform}</span>
                {selectedPort.installed_tag && <span>· {selectedPort.installed_tag}</span>}
              </span>
              <button type="button" className="console-picker-btn" onClick={() => setSelectedPort(null)}>
                <X size={14} /> Cerrar
              </button>
            </div>

            <div className="modal-hero">
              <PortCoverThumb
                title={selectedPort.game_title || selectedPort.name}
                platform={selectedPort.platform}
                src={portCoverSrc(selectedPort)}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, minWidth: 0 }}>
                <h2 style={{ margin: 0, fontFamily: 'var(--font-display)', fontSize: '1.45rem' }}>
                  {selectedPort.game_title || selectedPort.name}
                </h2>
                <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.9rem', lineHeight: 1.5 }}>
                  {selectedPort.note || selectedPort.description || selectedPort.name}
                </p>
                <div className="tech-tags">
                  <span className="tech-tag">{selectedPort.repository}</span>
                  {(selectedPort.supported_os || ['linux', 'windows']).map((osName) => (
                    <span key={osName} className="tech-tag">{osName}</span>
                  ))}
                  {selectedPort.installed && <span className="tech-tag verified">✓ Instalado</span>}
                </div>
              </div>
            </div>

            {selectedPort.requirements && selectedPort.requirements.length > 0 && (
              <div className="glass-panel" style={{ padding: '12px 16px', gap: 6 }}>
                <strong style={{ fontSize: '0.84rem', fontFamily: 'var(--font-display)' }}>Requisitos y archivos originales</strong>
                {selectedPort.requirements.map((r, idx) => (
                  <span
                    key={idx}
                    style={{
                      fontSize: '0.82rem',
                      color: r.ok === true ? '#86efac' : r.ok === false ? '#fbbf24' : 'var(--dim)',
                      lineHeight: 1.4,
                    }}
                  >
                    {r.ok === true ? '✓' : r.ok === false ? '!' : '•'} {r.text}
                  </span>
                ))}
              </div>
            )}

            {jobs[selectedPort.repository.toLowerCase()] && (
              <div className="pill-glass" style={{ justifyContent: 'space-between', padding: '10px 14px' }}>
                <span>{jobs[selectedPort.repository.toLowerCase()].message}</span>
                <strong>{jobs[selectedPort.repository.toLowerCase()].status}</strong>
              </div>
            )}

            <div className="action-row" style={{ justifyContent: 'flex-end' }}>
              {selectedPort.game_id && (
                <button
                  type="button"
                  className="btn-tactile btn-play-glow"
                  onClick={() => {
                    const gid = selectedPort.game_id!;
                    setSelectedPort(null);
                    setTab('library');
                    setSelectedGameId(gid);
                  }}
                >
                  <Play size={16} fill="currentColor" /> Abrir en Biblioteca
                </button>
              )}
              <button
                type="button"
                className={selectedPort.installed ? 'btn-tactile' : 'btn-tactile btn-play-glow'}
                disabled={jobs[selectedPort.repository.toLowerCase()]?.status === 'running'}
                onClick={() => void handleInstallPort(selectedPort.repository, selectedPort.game_title || selectedPort.name)}
              >
                <Download size={16} />
                {jobs[selectedPort.repository.toLowerCase()]?.status === 'running'
                  ? 'Instalando…'
                  : selectedPort.installed
                    ? 'Reinstalar / Actualizar'
                    : t.installPort}
              </button>
              <button
                type="button"
                className="btn-tactile"
                onClick={() => {
                  sound.confirmChime();
                  const repoUrl = selectedPort.repository.startsWith('web/longshot')
                    ? 'https://git.magicbean.dev/MagicBeanDev/Longshot'
                    : `https://github.com/${selectedPort.repository}`;
                  void openExternal(repoUrl);
                }}
              >
                <ExternalLink size={15} /> GitHub
              </button>
            </div>
          </div>
        </div>
      )}

      {/* UPDATE CHANGELOG MODAL */}
      {selectedUpdate && (
        <div className="modal-backdrop" onClick={() => setSelectedUpdate(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
              <span className="pill-glass" style={{ padding: '5px 11px', fontSize: '0.78rem' }}>
                {selectedUpdate.installed || 'Instalado'} <ArrowRight size={12} /> <strong style={{ color: '#4ade80' }}>{selectedUpdate.latest}</strong>
              </span>
              <button type="button" className="console-picker-btn" onClick={() => setSelectedUpdate(null)}>
                <X size={14} /> Cerrar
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
                Notas de la versión (Changelog)
              </strong>
              <pre className="modal-changelog">
                {changelogLoading ? 'Cargando changelog completo…' : (updateChangelog || 'Sin notas detalladas publicadas en esta versión.')}
              </pre>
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
                  {jobs[selectedUpdate.repository.toLowerCase()]?.status === 'running' ? 'Actualizando…' : 'Actualizar ahora'}
                </button>
              ) : selectedUpdate.kind === 'wii' ? (
                <button
                  type="button"
                  className="btn-tactile btn-accent-glow"
                  onClick={async () => {
                    sound.confirmChime();
                    await openClassicGtk();
                    showToast('Abriendo asistente de actualización WiiCompiled…');
                  }}
                >
                  <Wrench size={15} /> Abrir asistente WiiCompiled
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
                  <ExternalLink size={15} /> Ver en GitHub
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div className="toast-banner" role="status">
          <CheckCircle2 size={16} color="#22d3ee" />
          <span>{toast}</span>
        </div>
      )}
    </div>
  );
}
