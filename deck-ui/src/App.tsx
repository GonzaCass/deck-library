import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BatteryCharging,
  BatteryMedium,
  CheckCircle2,
  ChevronLeft,
  Compass,
  Download,
  ExternalLink,
  Gamepad2,
  Leaf,
  Play,
  RefreshCw,
  Search,
  Sparkles,
  Star,
  Volume2,
  VolumeX,
  Wifi,
  Wrench,
  Zap,
} from 'lucide-react';
import {
  type AppState,
  type CatalogPort,
  type GameItem,
  type PortJob,
  type Preferences,
  type SystemStatus,
  addToSteam,
  checkUpdatesNow,
  coverSrc,
  fetchCatalog,
  fetchJobs,
  fetchState,
  getSystemStatus,
  installPort,
  launchGame,
  openClassicGtk,
  openExternal,
  rescanLibrary,
  revokePairing,
  saveSettings,
  setProfile,
  startPairing,
  toggleFavorite,
} from './api';
import { sound } from './audio';
import { type DeckAction, useDeckControls } from './gamepad';
import { STRINGS } from './i18n';

type TabId = 'home' | 'library' | 'ports' | 'updates' | 'sync' | 'tools' | 'settings';
const TABS: TabId[] = ['home', 'library', 'ports', 'updates', 'sync', 'tools', 'settings'];

const PLATFORM_COLORS: Record<string, string> = {
  'Switch 2': '#ff2e63',
  Switch: '#f97316',
  'PlayStation 2': '#3b82f6',
  'PlayStation 3': '#60a5fa',
  'PlayStation 4': '#2563eb',
  PlayStation: '#6366f1',
  'Nintendo 64': '#f59e0b',
  'Xbox Series': '#22c55e',
  'Xbox 360': '#4ade80',
  Xbox: '#16a34a',
  'Wii U': '#06b6d4',
  Wii: '#38bdf8',
  GameCube: '#8b5cf6',
  'Game Boy Advance': '#a855f7',
  Arcade: '#ec4899',
  PC: '#22d3ee',
  Linux: '#22d3ee',
};

function accentFor(platform: string, fallback?: string): string {
  return fallback || PLATFORM_COLORS[platform] || '#22d3ee';
}

function monogram(title: string): string {
  const words = title.replace(/[^A-Za-z0-9 ]/g, '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return 'DL';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

const FALLBACK_STATE: AppState = {
  version: '2.0.0',
  demo: true,
  updates_count: 3,
  catalog_count: 534,
  switch2_ports_count: 23,
  preferences: {
    language: 'es',
    theme: 'dark',
    animations: true,
    sounds: true,
    sound_volume: 0.65,
    ui_scale: 1,
  },
  sync: {
    online: true,
    paired: true,
    peer_name: 'Deckstop PC (LAN)',
    endpoint: '192.168.88.10:39240',
    pairing_code: '',
  },
  switch2_emulators: {
    emulators: [
      {
        name: 'Eglantine (Djihads80)',
        url: 'https://github.com/Djihads80/Eglantine',
        systems: ['Linux', 'Windows', 'macOS'],
        note: 'Base principal comunitaria para Switch 2.',
      },
      {
        name: 'selevet-eglantine',
        url: 'https://github.com/sylvieistaken/selevet-eglantine',
        systems: ['Linux', 'Windows'],
        note: 'Optimizada para AMD Zen, recomendada para Donkey Kong Bananza.',
      },
    ],
  },
  library: [
    {
      id: 'demo-dkb',
      name: 'Donkey Kong Bananza',
      platform: 'Switch 2',
      kind: 'port',
      favorite: true,
      version: 'v1.4.2',
      size_gb: 14.2,
      fps: '60 FPS',
      badge: 'SWITCH 2 · PORT NATIVO',
      profile: 'performance',
      synced: true,
      in_steam: true,
      verified: true,
      tags: ['Vulkan', 'FSR', 'Steam Deck Verificado'],
      repository: 'Lucas-blip-png/dkb-pc-recomp',
      accent: '#ff2e63',
      note: 'Recompilación nativa de Donkey Kong Bananza con renderizador Vulkan, FSR y perfil de 60 FPS en Steam Deck.',
    },
    {
      id: 'demo-mkw',
      name: 'Mario Kart World',
      platform: 'Switch 2',
      kind: 'port',
      favorite: true,
      version: 'v1.0.0',
      size_gb: 18.6,
      fps: '60 FPS',
      badge: 'SWITCH 2 · PORT NATIVO',
      profile: 'balanced',
      synced: true,
      in_steam: true,
      verified: true,
      tags: ['Vulkan', 'NVN2-SPIRV', '60 FPS'],
      repository: 'adriadam10/mkw-recomp',
      accent: '#ff2e63',
      note: 'Recompilación estática de Mario Kart World (Switch 2) con traducción NVN2 a Vulkan.',
    },
    {
      id: 'demo-oot-longshot',
      name: 'The Legend of Zelda: Ocarina of Time',
      platform: 'Switch 2',
      kind: 'port',
      favorite: true,
      version: 'v3.0.0',
      size_gb: 4.8,
      fps: '60 FPS',
      badge: 'SWITCH 2 · LONGSHOT',
      profile: 'quality',
      synced: true,
      in_steam: true,
      verified: true,
      tags: ['Vulkan', 'Calidad / Rendimiento', 'Steam Deck'],
      repository: 'web/longshot',
      accent: '#f59e0b',
      note: 'Recompilación nativa Longshot de la edición de Switch 2 con perfiles de Calidad y Rendimiento.',
    },
    {
      id: 'demo-orbitals',
      name: 'Orbitals',
      platform: 'Switch 2',
      kind: 'port',
      favorite: false,
      version: 'v0.4.1',
      size_gb: 6.4,
      fps: '60 FPS',
      badge: 'SWITCH 2 · LIFTOFF',
      profile: 'performance',
      synced: true,
      in_steam: false,
      verified: true,
      tags: ['AppImage', 'Vulkan', 'Deckstop Sync'],
      repository: 'Dimi-Sama/OrbitalsPCRecomp',
      accent: '#06b6d4',
      note: 'Port nativo Liftoff de Orbitals con AppImage para Steam Deck y sincronización con Deckstop.',
    },
    {
      id: 'demo-mp4',
      name: 'Metroid Prime 4: Beyond',
      platform: 'Switch 2',
      kind: 'port',
      favorite: false,
      version: 'v1.1.0',
      size_gb: 15.1,
      fps: '60 FPS',
      badge: 'SWITCH 2 · APPIMAGE',
      profile: 'performance',
      synced: false,
      in_steam: true,
      verified: true,
      tags: ['AppImage', 'Vulkan', 'Gyro'],
      repository: 'linuxopt/mp4-recomp',
      accent: '#e11d48',
      note: 'AppImage autocontenido de Metroid Prime 4: Beyond optimizado para Linux y Steam Deck.',
    },
    {
      id: 'demo-gtavi',
      name: 'Grand Theft Auto VI · XSEmu',
      platform: 'Xbox Series',
      kind: 'port',
      favorite: false,
      version: 'Experimental',
      size_gb: 0.4,
      fps: 'Experimental',
      badge: 'XBOX SERIES · XSEMU',
      profile: 'compatibility',
      synced: false,
      in_steam: false,
      verified: false,
      tags: ['Proton', 'GDK Runner', 'Experimental'],
      repository: 'zortos293/XSEmu',
      accent: '#22c55e',
      note: 'Lanzador abierto XSEmu para capas GDK de Xbox Series X|S usadas por la comunidad con GTA VI.',
    },
  ],
};

function CoverGraphic({ game, focused }: { game: GameItem; focused?: boolean }) {
  const [failed, setFailed] = useState(false);
  const [isPortrait, setIsPortrait] = useState(true);
  const src = coverSrc(game);
  const accent = accentFor(game.platform, game.accent);
  return (
    <div className="cover-frame" style={{ ['--card-accent' as string]: accent }}>
      <span className="cover-platform-pill">{game.platform}</span>
      {game.favorite && (
        <span className="cover-fav-star" aria-label="Favorito">
          <Star size={14} fill="currentColor" />
        </span>
      )}
      {src && !failed ? (
        <>
          {!isPortrait && <img className="cover-img-bg" src={src} alt="" aria-hidden="true" />}
          <img
            className={`cover-img ${isPortrait ? 'portrait' : ''}`}
            src={src}
            alt={game.name}
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth && img.naturalHeight) {
                const ratio = img.naturalWidth / img.naturalHeight;
                // Portrait box arts (~0.62–0.78) fill cleanly; square/wide covers (PS1/N64/Steam banners) stay uncropped over blurred fill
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
      {focused !== undefined && (
        <span className="cover-play-pill">
          <Play size={13} fill="currentColor" /> Play
        </span>
      )}
    </div>
  );
}

export default function App() {
  const [state, setState] = useState<AppState>(FALLBACK_STATE);
  const [sys, setSys] = useState<SystemStatus>({ battery_percent: 84, charging: false, steam_deck: true, os: 'linux' });
  const [tab, setTab] = useState<TabId>('library');
  const [selectedGameId, setSelectedGameId] = useState<string | null>(null);
  const [focusedIndex, setFocusedIndex] = useState(0);
  const [platformFilter, setPlatformFilter] = useState<string>('All');
  const [portFilter, setPortFilter] = useState<string>('Switch 2');
  const [search, setSearch] = useState('');
  const [catalog, setCatalog] = useState<CatalogPort[]>([]);
  const [catalogTotal, setCatalogTotal] = useState(0);
  const [jobs, setJobs] = useState<Record<string, PortJob>>({});
  const [scanning, setScanning] = useState(false);
  const [checkingUpdates, setCheckingUpdates] = useState(false);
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

  useEffect(() => {
    void (async () => {
      const [liveState, liveSys] = await Promise.all([fetchState(), getSystemStatus()]);
      if (liveState) {
        setState(liveState);
        if (typeof liveState.battery_percent === 'number') {
          setSys((prev) => ({
            ...prev,
            battery_percent: liveState.battery_percent ?? prev.battery_percent,
            charging: Boolean(liveState.charging),
          }));
          return;
        }
      }
      setSys(liveSys);
    })();
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      const res = await fetchCatalog(portFilter, tab === 'ports' ? search : '');
      if (active && res) {
        setCatalog(res.items);
        setCatalogTotal(res.total);
      }
    })();
    return () => {
      active = false;
    };
  }, [portFilter, search, tab]);

  const filteredLibrary = useMemo(() => {
    const q = search.trim().toLowerCase();
    return state.library.filter((g) => {
      if (platformFilter !== 'All' && g.platform !== platformFilter) return false;
      if (q && !g.name.toLowerCase().includes(q) && !g.platform.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [state.library, platformFilter, search]);

  useEffect(() => {
    if (focusedIndex >= filteredLibrary.length) {
      setFocusedIndex(Math.max(0, filteredLibrary.length - 1));
    }
  }, [filteredLibrary.length, focusedIndex]);

  const selectedGame = useMemo(
    () => state.library.find((g) => g.id === selectedGameId) || null,
    [state.library, selectedGameId]
  );

  const focusedGame = selectedGame || filteredLibrary[focusedIndex] || state.library[0];
  const focusedCover = focusedGame ? coverSrc(focusedGame) : undefined;
  const ambientColor = focusedGame ? accentFor(focusedGame.platform, focusedGame.accent) : '#ff2e63';

  const switchTab = useCallback((next: TabId) => {
    sound.tabWhoosh();
    setSelectedGameId(null);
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
        const live = await fetchState();
        if (live) setState(live);
      }
    }, 1200);
    return () => window.clearInterval(id);
  }, [jobs, showToast]);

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
    async (port: CatalogPort) => {
      sound.confirmChime();
      const job = await installPort(port.repository);
      if (job) {
        setJobs((prev) => ({ ...prev, [port.repository.toLowerCase()]: job }));
        showToast(`${port.game_title || port.name}: ${job.message}`);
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

  const handleDeckAction = useCallback(
    (action: DeckAction) => {
      if (action === 'tabPrev' || action === 'tabNext') {
        const idx = TABS.indexOf(tab);
        const next = TABS[(idx + (action === 'tabNext' ? 1 : TABS.length - 1)) % TABS.length];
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
      if (tab === 'library' || tab === 'home') {
        if (action === 'right' && filteredLibrary.length) {
          sound.navTick();
          setFocusedIndex((i) => (i + 1) % filteredLibrary.length);
        } else if (action === 'left' && filteredLibrary.length) {
          sound.navTick();
          setFocusedIndex((i) => (i - 1 + filteredLibrary.length) % filteredLibrary.length);
        } else if (action === 'confirm' && filteredLibrary[focusedIndex]) {
          sound.confirmChime();
          setSelectedGameId(filteredLibrary[focusedIndex].id);
        } else if (action === 'options' && filteredLibrary[focusedIndex]) {
          void handleFavorite(filteredLibrary[focusedIndex]);
        }
      }
    },
    [filteredLibrary, focusedIndex, handleFavorite, handlePlay, handleProfile, selectedGame, switchTab, tab]
  );

  useDeckControls(handleDeckAction);

  const libraryFilters = useMemo(() => {
    const set = new Set<string>(['Switch 2', 'Switch', 'PlayStation 2', 'Nintendo 64', 'Xbox Series']);
    state.library.forEach((g) => set.add(g.platform));
    return ['All', ...Array.from(set)];
  }, [state.library]);

  const portFilters = ['Switch 2', 'Xbox Series', 'Switch', 'PlayStation 2', 'Nintendo 64', 'Xbox 360', 'PlayStation', 'All'];

  return (
    <div
      className="deck-shell"
      data-theme={prefs.theme}
      data-animations={prefs.animations ? 'true' : 'false'}
      style={{ ['--ambient' as string]: ambientColor }}
    >
      {focusedCover && (
        <div
          className="ambient-cover-blur"
          style={{ backgroundImage: `url("${focusedCover}")` }}
          aria-hidden="true"
        />
      )}
      {/* TOP BAR */}
      {!selectedGame ? (
        <header className="top-bar">
          <div className="brand-mark">
            <div className="brand-icon">
              <img src="./app-icon.png" alt="Deck Library" />
            </div>
            <div className="brand-title">
              <strong>DECK</strong>
              <span>LIBRARY</span>
            </div>
          </div>

          <nav className="nav-pill-bar" aria-label="Navegación principal">
            {TABS.map((id) => {
              const label =
                id === 'home' ? t.navHome
                : id === 'library' ? t.navLibrary
                : id === 'ports' ? t.navPorts
                : id === 'updates' ? t.navUpdates
                : id === 'sync' ? t.navSync
                : id === 'tools' ? t.navTools
                : t.navSettings;
              return (
                <button
                  key={id}
                  type="button"
                  className={`nav-tab ${tab === id ? 'active' : ''}`}
                  onClick={() => switchTab(id)}
                >
                  <span>{label}</span>
                  {id === 'updates' && state.updates_count > 0 && (
                    <span className="nav-badge">{state.updates_count}</span>
                  )}
                </button>
              );
            })}
          </nav>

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
                    <span className="platform-dot" style={{ ['--pill-color' as string]: '#fff' }} />
                    {selectedGame.badge}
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
                  {selectedGame.note || `${t.nativePort} · ${selectedGame.synced ? t.syncedWithDeckstop : selectedGame.platform}`}
                </p>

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
                    onClick={() => switchTab('sync')}
                  >
                    <RefreshCw size={16} /> {t.syncDeckstop}
                  </button>
                  <button
                    type="button"
                    className="btn-tactile"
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

            <div className="profiles-section">
              <h3>{t.performanceProfile}</h3>
              <div className="profiles-grid">
                {(
                  [
                    { id: 'balanced', title: t.profileBalanced, sub: t.profileBalancedSub, icon: <Leaf size={20} color="#34d399" /> },
                    { id: 'performance', title: t.profilePerf, sub: t.profilePerfSub, icon: <Zap size={20} color="#2dd4bf" /> },
                    { id: 'quality', title: t.profileQuality, sub: t.profileQualitySub, icon: <Sparkles size={20} color="#fbbf24" /> },
                  ] as const
                ).map((p) => {
                  const active = selectedGame.profile === p.id;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      className={`profile-card ${active ? 'active' : ''}`}
                      onClick={() => void handleProfile(selectedGame, p.id)}
                    >
                      <span className="profile-icon">{p.icon}</span>
                      <span className="profile-body">
                        <span className="profile-head">
                          <strong>{p.title}</strong>
                          {active && <span className="active-pill">{t.activeBadge}</span>}
                        </span>
                        <span>{p.sub}</span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </section>
        ) : tab === 'home' ? (
          <section className="page-enter" key="home">
            <div className="home-hero">
              <div>
                <div className="home-eyebrow">{t.homeHeroEyebrow}</div>
                <h1>{focusedGame?.name || 'Deck Library'}</h1>
                <p>{focusedGame?.note}</p>
                <div className="action-row">
                  {focusedGame && (
                    <button
                      type="button"
                      className="btn-tactile btn-play-glow"
                      onClick={() => void handlePlay(focusedGame)}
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
                  <strong style={{ color: '#ff2e63' }}>{state.switch2_ports_count || 23}</strong>
                  <span>Ports Switch 2</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#22d3ee' }}>{state.catalog_count || 534}</strong>
                  <span>Catálogo total</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#22c55e' }}>{state.library.length}</strong>
                  <span>En biblioteca</span>
                </div>
                <div className="stat-tile">
                  <strong style={{ color: '#a855f7' }}>Rust + Tauri</strong>
                  <span>Motor 60 FPS</span>
                </div>
              </div>
            </div>

            <div className="section-head">
              <div>
                <h1>{t.homeContinue}</h1>
              </div>
            </div>
            <div className="cover-grid">
              {state.library.slice(0, 6).map((game, i) => (
                <button
                  key={game.id}
                  type="button"
                  className={`game-card ${i === focusedIndex ? 'focused' : ''}`}
                  style={{ ['--i' as string]: i }}
                  onMouseEnter={() => {
                    if (focusedIndex !== i) {
                      sound.navTick();
                      setFocusedIndex(i);
                    }
                  }}
                  onClick={() => {
                    sound.confirmChime();
                    setSelectedGameId(game.id);
                  }}
                >
                  <CoverGraphic game={game} focused={i === focusedIndex} />
                  <div className="card-meta">
                    <strong>{game.name}</strong>
                    <span>{game.kind === 'port' ? `${t.nativePort} · ${game.fps}` : game.platform}</span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        ) : tab === 'library' ? (
          <section className="page-enter" key="library">
            <div className="filter-row" style={{ justifyContent: 'space-between' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                {libraryFilters.map((plat) => {
                  const isAll = plat === 'All';
                  const active = platformFilter === plat;
                  const col = PLATFORM_COLORS[plat] || '#22d3ee';
                  return (
                    <button
                      key={plat}
                      type="button"
                      className={`filter-pill ${active ? (isAll ? 'active' : 'active-colored') : ''}`}
                      style={{ ['--pill-color' as string]: col }}
                      onClick={() => {
                        sound.togglePop(true);
                        setPlatformFilter(plat);
                        setFocusedIndex(0);
                      }}
                    >
                      {!isAll && <span className="platform-dot" />}
                      <span>{isAll ? t.allPlatforms : plat}</span>
                    </button>
                  );
                })}
              </div>
              <button
                type="button"
                className="filter-pill"
                disabled={scanning}
                onClick={() => void handleRescan()}
              >
                <RefreshCw size={14} />
                <span>{scanning ? 'Escaneando…' : t.rescanLibrary}</span>
              </button>
            </div>

            <div className="cover-grid">
              {filteredLibrary.map((game, i) => (
                <button
                  key={game.id}
                  type="button"
                  className={`game-card ${i === focusedIndex ? 'focused' : ''}`}
                  style={{ ['--i' as string]: i }}
                  onMouseEnter={() => {
                    if (focusedIndex !== i) {
                      sound.navTick();
                      setFocusedIndex(i);
                    }
                  }}
                  onClick={() => {
                    sound.confirmChime();
                    setSelectedGameId(game.id);
                  }}
                >
                  <CoverGraphic game={game} focused={i === focusedIndex} />
                  <div className="card-meta">
                    <strong>{game.name}</strong>
                    <span>{game.kind === 'port' ? `${t.nativePort} · ${game.fps}` : game.platform}</span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        ) : tab === 'ports' ? (
          <section className="page-enter" key="ports">
            <div className="section-head">
              <div>
                <h1>{t.portsTitle}</h1>
                <p>{t.portsSubtitle}</p>
              </div>
              <span className="pill-glass">{catalogTotal || catalog.length} ports</span>
            </div>

            <div className="filter-row">
              {portFilters.map((plat) => {
                const isAll = plat === 'All';
                const active = portFilter === plat;
                const col = PLATFORM_COLORS[plat] || '#22d3ee';
                return (
                  <button
                    key={plat}
                    type="button"
                    className={`filter-pill ${active ? (isAll ? 'active' : 'active-colored') : ''}`}
                    style={{ ['--pill-color' as string]: col }}
                    onClick={() => {
                      sound.togglePop(true);
                      setPortFilter(plat);
                    }}
                  >
                    {!isAll && <span className="platform-dot" />}
                    <span>{isAll ? t.allPlatforms : plat}</span>
                  </button>
                );
              })}
            </div>

            <div className="ports-grid">
              {catalog.map((port) => {
                const col = accentFor(port.platform);
                const repoUrl = port.repository.startsWith('web/longshot')
                  ? 'https://git.magicbean.dev/MagicBeanDev/Longshot'
                  : `https://github.com/${port.repository}`;
                return (
                  <article
                    key={port.repository}
                    className="port-card"
                    style={{ ['--card-accent' as string]: col }}
                  >
                    <div className="port-card-top">
                      <span
                        className="pill-crimson"
                        style={{ ['--ambient' as string]: col, padding: '4px 10px', fontSize: '0.68rem' }}
                      >
                        {port.platform}
                      </span>
                      <span className="pill-glass" style={{ padding: '4px 9px', fontSize: '0.7rem' }}>
                        {(port.supported_os || ['linux', 'windows']).join(' · ')}
                      </span>
                    </div>
                    <h3>{port.game_title || port.name}</h3>
                    <p>{port.note || port.description || port.name}</p>
                    <div className="port-card-foot">
                      <span className="repo-code">{jobs[port.repository.toLowerCase()]?.message || port.repository}</span>
                      <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                        {port.installed ? (
                          <span className="pill-glass" style={{ padding: '6px 10px', fontSize: '0.74rem', color: '#86efac' }}>
                            {t.installedBadge}
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="btn-tactile btn-play-glow"
                            style={{ height: 32, padding: '0 12px', fontSize: '0.76rem' }}
                            disabled={jobs[port.repository.toLowerCase()]?.status === 'running'}
                            onClick={() => void handleInstallPort(port)}
                          >
                            <Download size={13} /> {jobs[port.repository.toLowerCase()]?.status === 'running' ? '…' : t.installPort}
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-tactile"
                          style={{ height: 32, padding: '0 10px', fontSize: '0.76rem' }}
                          onClick={() => {
                            sound.confirmChime();
                            void openExternal(repoUrl);
                          }}
                        >
                          <ExternalLink size={13} />
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        ) : tab === 'sync' ? (
          <section className="page-enter" key="sync">
            <div className="section-head">
              <div>
                <h1>{t.syncTitle}</h1>
                <p>{t.syncSubtitle}</p>
              </div>
            </div>
            <div className="glass-panel">
              <div className="action-row">
                <button
                  type="button"
                  className="btn-tactile btn-accent-glow"
                  onClick={async () => {
                    sound.confirmChime();
                    const next = await startPairing();
                    if (next) setState((prev) => ({ ...prev, sync: next }));
                    else {
                      setState((prev) => ({
                        ...prev,
                        sync: { ...prev.sync, pairing_code: String(Math.floor(100000 + Math.random() * 899999)) },
                      }));
                    }
                    showToast(t.toastPaired);
                  }}
                >
                  <RefreshCw size={16} /> {t.generateCode}
                </button>
                <button
                  type="button"
                  className="btn-tactile"
                  onClick={async () => {
                    sound.backSwoop();
                    const next = await revokePairing();
                    if (next) setState((prev) => ({ ...prev, sync: next }));
                    else setState((prev) => ({ ...prev, sync: { ...prev.sync, paired: false, online: false, pairing_code: '' } }));
                    showToast(t.toastRevoked);
                  }}
                >
                  {t.revokeLink}
                </button>
              </div>
              <div className="code-box">
                <div className="code-tile">
                  <span>{t.deckAddress}</span>
                  <strong>{state.sync.endpoint || '192.168.88.10:39240'}</strong>
                </div>
                <div className="code-tile">
                  <span>{t.pairCode}</span>
                  <strong>{state.sync.pairing_code || '— — — — — —'}</strong>
                </div>
              </div>
            </div>
          </section>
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
                    <Wrench size={18} color="#22d3ee" />
                    <strong>{t.toolsNup}</strong>
                  </div>
                  <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.88rem' }}>{t.toolsNupDesc}</p>
                </div>
                <button
                  type="button"
                  className="btn-tactile btn-accent-glow"
                  onClick={async () => {
                    sound.confirmChime();
                    await openClassicGtk();
                    showToast(t.openClassic);
                  }}
                >
                  <Wrench size={15} /> {t.openClassic}
                </button>
              </div>
              <p style={{ margin: 0, color: 'var(--dim)', fontSize: '0.8rem' }}>{t.openClassicDesc}</p>
            </div>
            <h3 style={{ margin: '0 0 12px', fontFamily: 'var(--font-display)' }}>{t.toolsSwitch2}</h3>
            <div className="ports-grid">
              {state.switch2_emulators.emulators.map((emu) => (
                <article key={emu.name} className="port-card" style={{ ['--card-accent' as string]: '#ff2e63' }}>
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
                      showToast(res.count > 0 ? `${res.count} actualizaciones disponibles` : t.updatesEmpty);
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
              {state.updates_count > 0 ? (
                <div className="ports-grid">
                  {state.library.slice(0, state.updates_count).map((g) => (
                    <div key={g.id} className="port-card" style={{ ['--card-accent' as string]: accentFor(g.platform, g.accent) }}>
                      <div className="port-card-top">
                        <span className="pill-crimson" style={{ ['--ambient' as string]: accentFor(g.platform, g.accent) }}>
                          {g.platform}
                        </span>
                        <span className="pill-glass">{g.version}</span>
                      </div>
                      <h3>{g.name}</h3>
                      <p>{g.note}</p>
                    </div>
                  ))}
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
                  <div className="action-row" style={{ margin: 0 }}>
                    {(['es', 'en'] as const).map((lng) => (
                      <button
                        key={lng}
                        type="button"
                        className={`filter-pill ${prefs.language === lng ? 'active' : ''}`}
                        onClick={() => void updatePref({ language: lng })}
                      >
                        {lng === 'es' ? 'Español' : 'English'}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="setting-row">
                  <strong>{t.settingsTheme}</strong>
                  <div className="action-row" style={{ margin: 0 }}>
                    {(['dark', 'light'] as const).map((th) => (
                      <button
                        key={th}
                        type="button"
                        className={`filter-pill ${prefs.theme === th ? 'active' : ''}`}
                        onClick={() => void updatePref({ theme: th })}
                      >
                        {th === 'dark' ? 'Oscuro' : 'Claro'}
                      </button>
                    ))}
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
                <span className="hint-item"><span className="btn-glyph bumper">LB / RB</span> {t.tabsHint}</span>
                <span className="hint-item"><span className="btn-glyph b">B</span> {t.backHint}</span>
              </>
            )}
          </div>
          <div className="deckstop-pill">
            <span className={`live-dot ${state.sync.online ? '' : 'offline'}`} />
            <span>{state.sync.online ? t.deckstopOnline : t.deckstopOffline}</span>
          </div>
        </div>
      </footer>

      {toast && (
        <div className="toast-banner" role="status">
          <CheckCircle2 size={16} color="#22d3ee" />
          <span>{toast}</span>
        </div>
      )}
    </div>
  );
}
