import React, { useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  ExternalLink,
  FolderOpen,
  HardDrive,
  Layers,
  RefreshCw,
  Save,
  ShieldCheck,
  Sliders,
  Sparkles,
  TriangleAlert,
  Upload,
} from 'lucide-react';
import {
  type EcosystemSummary,
  type Switch2Emulator,
  type SyncStatus,
  importLocalBios,
  openExternal,
  openSyncFolder,
  rescanEcosystem,
  revokePairing,
  saveSyncPrefs,
  startPairing,
} from './api';
import { sound } from './audio';

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val >= 100 || idx === 0 ? Math.round(val) : val.toFixed(idx >= 3 ? 2 : 1)} ${units[idx]}`;
}

export function StorageBarsCard({ ecosystem, compact = false }: { ecosystem: EcosystemSummary | null; compact?: boolean }) {
  const volumes = ecosystem?.storage || [];
  if (!volumes.length) return null;
  return (
    <div className={compact ? 'storage-compact-list' : 'storage-grid'}>
      {volumes.map((vol) => {
        const pct = Math.min(100, Math.max(0, vol.used_percent));
        const warnClass = vol.used_percent >= 94 ? 'danger' : vol.low_space ? 'warn' : 'ok';
        return (
          <div key={vol.id} className={`storage-card ${warnClass}`}>
            <div className="storage-head">
              <span className="storage-title">
                <HardDrive size={14} /> {vol.label}
              </span>
              <strong className={`storage-free ${warnClass}`}>
                {formatBytes(vol.free_bytes)} libres
              </strong>
            </div>
            <div className="storage-bar">
              <div className={`storage-fill ${warnClass}`} style={{ width: `${pct}%` }} />
            </div>
            <div className="storage-foot">
              <span>{formatBytes(vol.used_bytes)} / {formatBytes(vol.total_bytes)} ({pct}%)</span>
              <span>Utilizable para sync: <strong>{formatBytes(vol.usable_bytes)}</strong> (margen {formatBytes(vol.reserve_bytes)})</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function EmuDeckSection({
  ecosystem,
  onEcosystemChange,
  showToast,
}: {
  ecosystem: EcosystemSummary | null;
  onEcosystemChange: (next: EcosystemSummary) => void;
  showToast: (msg: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  const handleRescan = async () => {
    sound.confirmChime();
    setBusy(true);
    try {
      const next = await rescanEcosystem();
      if (next) {
        onEcosystemChange(next);
        showToast('Ecosistema EmuDeck / ES-DE reescaneado.');
      }
    } finally {
      setBusy(false);
    }
  };

  const handleTogglePreferEmuDeck = async () => {
    if (!ecosystem) return;
    const nextVal = !ecosystem.sync_prefs.prefer_emudeck;
    sound.togglePop(nextVal);
    const res = await saveSyncPrefs({ prefer_emudeck: nextVal });
    if (res.ok && res.data) {
      onEcosystemChange(res.data);
      showToast(nextVal ? 'Reutilizando rutas de EmuDeck / ES-DE automáticamente.' : 'Usando carpetas espejo de ~/DeckLibrary.');
    }
  };

  if (!ecosystem) {
    return (
      <div className="glass-panel">
        <p style={{ margin: 0, color: 'var(--dim)' }}>Detectando EmuDeck, ES-DE y almacenamiento…</p>
      </div>
    );
  }

  const { emudeck, esde } = ecosystem;

  return (
    <section className="page-enter" key="emudeck">
      <div className="section-head">
        <div>
          <h1>EmuDeck y EmulationStation (ES-DE)</h1>
          <p>Autodetección y reutilización directa de tus ROMs, BIOS, partidas, texturas y temas en SteamOS.</p>
        </div>
        <button type="button" className="btn-tactile btn-accent-glow" disabled={busy} onClick={() => void handleRescan()}>
          <RefreshCw size={15} /> {busy ? 'Escaneando…' : 'Reescanear ecosistema'}
        </button>
      </div>

      <div className="eco-status-grid">
        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Layers size={20} color="#22d3ee" />
              <strong>EmuDeck</strong>
            </div>
            <span className={`eco-pill ${emudeck.installed ? 'ok' : 'muted'}`}>
              {emudeck.installed ? 'Detectado' : 'No detectado'}
            </span>
          </div>
          <div className="eco-path-list">
            <div><span>Raíz:</span><code>{emudeck.root}</code></div>
            <div><span>ROMs:</span><code>{emudeck.roms}</code></div>
            <div><span>Partidas:</span><code>{emudeck.saves}</code></div>
            <div><span>BIOS:</span><code>{emudeck.bios}</code></div>
            <div><span>Texturas:</span><code>{emudeck.texturepacks}</code></div>
          </div>
          <div className="action-row" style={{ marginTop: 4 }}>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ path: emudeck.root })}>
              <FolderOpen size={14} /> Abrir carpeta Emulation
            </button>
          </div>
        </div>

        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Sparkles size={20} color="#a78bfa" />
              <strong>EmulationStation (ES-DE)</strong>
            </div>
            <span className={`eco-pill ${esde.installed ? 'ok' : 'muted'}`}>
              {esde.installed ? 'Detectado' : 'No detectado'}
            </span>
          </div>
          <div className="eco-path-list">
            <div><span>Raíz:</span><code>{esde.root}</code></div>
            <div><span>Tema activo:</span><code>{esde.theme || 'Predeterminado'}</code></div>
            <div><span>Temas:</span><strong>{esde.themes_count}</strong> · <span>Gamelists:</span><strong>{esde.gamelists_count}</strong> · <span>Colecciones:</span><strong>{esde.collections_count}</strong></div>
            <div><span>Media descargada:</span><code>{esde.media_path || 'Sin carpeta de media'}</code></div>
          </div>
          <div className="action-row" style={{ marginTop: 4 }}>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ path: esde.root })}>
              <FolderOpen size={14} /> Abrir carpeta ES-DE
            </button>
          </div>
        </div>
      </div>

      <div className="glass-panel" style={{ marginBottom: 16 }}>
        <div className="setting-row">
          <div>
            <strong>Reutilizar carpetas de EmuDeck / ES-DE al sincronizar</strong>
            <div style={{ fontSize: '0.82rem', color: 'var(--dim)', marginTop: 2 }}>
              Evita duplicar archivos: Deck Library sincroniza directo sobre tus carpetas de EmuDeck ({emudeck.roms}, {emudeck.saves}, {emudeck.bios}) y ES-DE.
            </div>
          </div>
          <button
            type="button"
            className={`toggle-switch ${ecosystem.sync_prefs.prefer_emudeck ? 'on' : ''}`}
            aria-pressed={ecosystem.sync_prefs.prefer_emudeck}
            onClick={() => void handleTogglePreferEmuDeck()}
          >
            <span className="toggle-knob" />
          </button>
        </div>
      </div>

      <div className="glass-panel">
        <strong style={{ fontFamily: 'var(--font-display)', fontSize: '0.96rem' }}>Espacio disponible en tus discos</strong>
        <StorageBarsCard ecosystem={ecosystem} />
      </div>
    </section>
  );
}

export function EmulatorsSection({
  ecosystem,
  switch2Emulators,
  language,
}: {
  ecosystem: EcosystemSummary | null;
  switch2Emulators: Switch2Emulator[];
  language: 'es' | 'en';
}) {
  const emulators = ecosystem?.emulators || [];
  const installedCount = emulators.filter((e) => e.installed).length;

  return (
    <section className="page-enter" key="emulators">
      <div className="section-head">
        <div>
          <h1>Emuladores en SteamOS</h1>
          <p>{installedCount} de {emulators.length} emuladores nativos detectados. Los binarios de Windows (.exe/.dll) nunca se copian a Linux.</p>
        </div>
        <span className="eco-pill ok">
          <ShieldCheck size={14} /> Protección de SO activa (Linux / SteamOS)
        </span>
      </div>

      <div className="emu-grid">
        {emulators.map((emu) => (
          <div key={emu.id} className={`glass-panel emu-card ${emu.installed ? 'installed' : ''}`}>
            <div className="eco-card-head">
              <strong>{emu.name}</strong>
              <span className={`eco-pill ${emu.installed ? 'ok' : 'muted'}`}>{emu.source}</span>
            </div>
            <span style={{ fontSize: '0.8rem', color: 'var(--dim)' }}>{emu.systems}</span>
            <code className="emu-cmd">{emu.command || (emu.flatpak_id ? `Flatpak: ${emu.flatpak_id}` : 'Instalar vía EmuDeck / Discover')}</code>
          </div>
        ))}
      </div>

      {switch2Emulators.length > 0 && (
        <>
          <h3 style={{ margin: '20px 0 12px', fontFamily: 'var(--font-display)' }}>Forks y emuladores Switch 2 (Linux / AppImage)</h3>
          <div className="ports-grid">
            {switch2Emulators.map((emu) => (
              <article key={emu.name} className="port-card" style={{ ['--card-accent' as string]: '#e60012' }}>
                <h3>{emu.name}</h3>
                <p>{language === 'en' && emu.note_en ? emu.note_en : emu.note}</p>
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
        </>
      )}
    </section>
  );
}

export function BiosSavesSection({
  ecosystem,
  onEcosystemChange,
  showToast,
}: {
  ecosystem: EcosystemSummary | null;
  onEcosystemChange: (next: EcosystemSummary) => void;
  showToast: (msg: string) => void;
}) {
  const [sourcePath, setSourcePath] = useState('');
  const [importing, setImporting] = useState(false);

  const handleImport = async () => {
    if (!sourcePath.trim()) {
      showToast('Ingresá la ruta local de tu carpeta o .zip de BIOS.');
      return;
    }
    sound.confirmChime();
    setImporting(true);
    try {
      const res = await importLocalBios(sourcePath.trim());
      if (res.ok && res.data) {
        showToast(`BIOS importadas: ${res.data.copied} copiadas (${res.data.skipped} ya existían).`);
        setSourcePath('');
        const fresh = await rescanEcosystem();
        if (fresh) onEcosystemChange(fresh);
      } else {
        sound.errorBuzz();
        showToast(res.error || 'No se pudieron importar las BIOS.');
      }
    } finally {
      setImporting(false);
    }
  };

  if (!ecosystem) {
    return <div className="glass-panel"><p style={{ margin: 0, color: 'var(--dim)' }}>Cargando BIOS y partidas…</p></div>;
  }

  return (
    <section className="page-enter" key="bios">
      <div className="section-head">
        <div>
          <h1>BIOS, Partidas y Carpeta Sync</h1>
          <p>Organizá tus volcados locales de BIOS y revisá la estructura espejo compartida con Deckstop.</p>
        </div>
      </div>

      <div className="eco-status-grid">
        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Cpu size={19} color="#38bdf8" />
              <strong>BIOS locales ({ecosystem.bios_summary.origin})</strong>
            </div>
            <span className="eco-pill ok">{ecosystem.bios_summary.files} archivos · {formatBytes(ecosystem.bios_summary.bytes)}</span>
          </div>
          <code className="emu-cmd">{ecosystem.bios_summary.path}</code>
          <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--dim)' }}>
            Importá tus propias copias locales desde una carpeta o un archivo <code>.zip</code> en la Deck, o envialas verificadas desde Deckstop en la pestaña Sync.
          </p>
          <div className="bios-import-row">
            <input
              type="text"
              className="deck-text-input"
              value={sourcePath}
              onChange={(e) => setSourcePath(e.target.value)}
              placeholder="/home/deck/Downloads/mis-bios.zip o carpeta local"
            />
            <button type="button" className="btn-tactile btn-accent-glow" disabled={importing} onClick={() => void handleImport()}>
              <Upload size={15} /> {importing ? 'Importando…' : 'Importar'}
            </button>
          </div>
          <div className="action-row">
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'bios' })}>
              <FolderOpen size={14} /> Abrir carpeta de BIOS
            </button>
          </div>
        </div>

        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Save size={19} color="#34d399" />
              <strong>Partidas guardadas ({ecosystem.saves_summary.origin})</strong>
            </div>
            <span className="eco-pill ok">{ecosystem.saves_summary.files} archivos · {formatBytes(ecosystem.saves_summary.bytes)}</span>
          </div>
          <code className="emu-cmd">{ecosystem.saves_summary.path}</code>
          <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--dim)' }}>
            Carpeta espejo dedicada para sincronización rápida con TodoJuegos / Deckstop:
          </p>
          <code className="emu-cmd">{ecosystem.sync_root}</code>
          <div className="action-row">
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'partidas' })}>
              <FolderOpen size={14} /> Abrir partidas
            </button>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'sync' })}>
              <FolderOpen size={14} /> Abrir ~/DeckLibrary/sync
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

export function SyncSection({
  sync,
  ecosystem,
  onSyncChange,
  onEcosystemChange,
  showToast,
}: {
  sync: SyncStatus;
  ecosystem: EcosystemSummary | null;
  onSyncChange: (next: SyncStatus) => void;
  onEcosystemChange: (next: EcosystemSummary) => void;
  showToast: (msg: string) => void;
}) {
  const [mode, setMode] = useState<'easy' | 'advanced'>('easy');
  const [saving, setSaving] = useState(false);

  const prefs = ecosystem?.sync_prefs;
  const categories = ecosystem?.categories || [];

  const toggleCategory = async (catId: string) => {
    if (!prefs) return;
    const exists = prefs.easy_categories.includes(catId);
    const nextList = exists ? prefs.easy_categories.filter((c) => c !== catId) : [...prefs.easy_categories, catId];
    sound.togglePop(!exists);
    setSaving(true);
    try {
      const res = await saveSyncPrefs({ easy_categories: nextList });
      if (res.ok && res.data) onEcosystemChange(res.data);
    } finally {
      setSaving(false);
    }
  };

  const setConflict = async (policy: 'newer' | 'skip' | 'overwrite') => {
    sound.togglePop(true);
    const res = await saveSyncPrefs({ conflict_policy: policy });
    if (res.ok && res.data) {
      onEcosystemChange(res.data);
      showToast('Política de conflictos guardada.');
    }
  };

  const updateCustomRoute = async (catId: string, routeValue: string) => {
    if (!prefs) return;
    const nextRoutes = { ...prefs.custom_routes };
    if (!routeValue.trim()) delete nextRoutes[catId];
    else nextRoutes[catId] = routeValue.trim();
    const res = await saveSyncPrefs({ custom_routes: nextRoutes });
    if (res.ok && res.data) {
      onEcosystemChange(res.data);
      showToast('Ruta de destino actualizada.');
    }
  };

  const osPolicyLabel = (policy: string) => {
    if (policy === 'emulator_configs_only') return 'Solo configs · bloquea .exe/.dll';
    if (policy === 'linux_ports_only') return 'Solo ports Linux · excluye Windows';
    return 'Filtra binarios Windows (.exe/.dll)';
  };

  return (
    <section className="page-enter" key="sync">
      <div className="section-head">
        <div>
          <h1>Sincronización con Deckstop</h1>
          <p>Estructura espejo unificada (sync/ + EmuDeck/ES-DE), control de espacio en disco y protección de SO.</p>
        </div>
        <div className="segment-group" role="tablist" aria-label="Modo de sincronización">
          <button
            type="button"
            className={`segment-btn ${mode === 'easy' ? 'active' : ''}`}
            onClick={() => {
              sound.togglePop(true);
              setMode('easy');
            }}
          >
            <CheckCircle2 size={14} /> Modo Fácil
          </button>
          <button
            type="button"
            className={`segment-btn ${mode === 'advanced' ? 'active' : ''}`}
            onClick={() => {
              sound.togglePop(true);
              setMode('advanced');
            }}
          >
            <Sliders size={14} /> Modo Avanzado
          </button>
        </div>
      </div>

      {/* Pairing + Space Guard top strip */}
      <div className="eco-status-grid">
        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <strong>Vínculo en red local (TLS)</strong>
            <span className={`eco-pill ${sync.paired ? 'ok' : 'muted'}`}>
              {sync.paired ? (sync.online ? 'Conectado' : 'Vinculado') : 'Sin vincular'}
            </span>
          </div>
          <div className="code-box" style={{ gridTemplateColumns: '1fr 1fr' }}>
            <div className="code-tile">
              <span>Dirección de la Deck</span>
              <strong style={{ fontSize: '1.02rem' }}>{sync.endpoint || '—'}</strong>
            </div>
            <div className="code-tile">
              <span>Código de vinculación</span>
              <strong style={{ fontSize: '1.02rem' }}>{sync.pairing_code || 'Generar código'}</strong>
            </div>
          </div>
          <div className="action-row">
            <button
              type="button"
              className="btn-tactile btn-accent-glow"
              onClick={async () => {
                sound.confirmChime();
                const next = await startPairing();
                if (next) onSyncChange(next);
                showToast('Código generado por 10 minutos.');
              }}
            >
              <RefreshCw size={15} /> Generar código
            </button>
            <button
              type="button"
              className="btn-tactile"
              onClick={async () => {
                sound.backSwoop();
                const next = await revokePairing();
                if (next) onSyncChange(next);
                showToast('Vínculo revocado.');
              }}
            >
              Revocar
            </button>
          </div>
        </div>

        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <strong>Protección de espacio en disco</strong>
            <span className="eco-pill ok"><ShieldCheck size={13} /> Bloqueo automático</span>
          </div>
          <StorageBarsCard ecosystem={ecosystem} compact />
          <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--dim)' }}>
            Si una sincronización desde PC supera el espacio utilizable (manteniendo 1–2 GB de margen), Deck Library la bloquea antes de escribir datos.
          </p>
        </div>
      </div>

      {mode === 'easy' ? (
        <div className="glass-panel">
          <div className="eco-card-head">
            <div>
              <strong style={{ fontFamily: 'var(--font-display)', fontSize: '1rem' }}>
                Modo Fácil · Elegí qué categorías sincronizar
              </strong>
              <p style={{ margin: '4px 0 0', color: 'var(--dim)', fontSize: '0.84rem' }}>
                Activá los checks que querés mantener sincronizados entre tu carpeta TodoJuegos y esta Steam Deck.
              </p>
            </div>
            {ecosystem && (
              <button
                type="button"
                className="console-picker-btn"
                onClick={async () => {
                  const nextVal = !ecosystem.sync_prefs.prefer_emudeck;
                  sound.togglePop(nextVal);
                  const res = await saveSyncPrefs({ prefer_emudeck: nextVal });
                  if (res.ok && res.data) onEcosystemChange(res.data);
                }}
              >
                <Layers size={14} /> {ecosystem.sync_prefs.prefer_emudeck ? 'Usando EmuDeck / ES-DE' : 'Usando ~/DeckLibrary'}
              </button>
            )}
          </div>

          <div className="sync-check-grid">
            {categories.map((cat) => {
              const checked = prefs?.easy_categories.includes(cat.id) ?? cat.enabled;
              return (
                <label
                  key={cat.id}
                  className={`sync-check-card ${checked ? 'checked' : ''}`}
                >
                  <div className="sync-check-top">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={saving}
                      onChange={() => void toggleCategory(cat.id)}
                    />
                    <strong>{cat.label}</strong>
                    <span className="eco-pill muted">{cat.origin}</span>
                  </div>
                  <p className="sync-check-desc">{cat.description}</p>
                  <div className="sync-check-meta">
                    <code>{cat.path}</code>
                    <span>{cat.files} archivos · {formatBytes(cat.bytes)}</span>
                  </div>
                  <div className="sync-os-tag">
                    <ShieldCheck size={12} /> {osPolicyLabel(cat.os_policy)}
                  </div>
                </label>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="glass-panel">
          <div className="eco-card-head">
            <div>
              <strong style={{ fontFamily: 'var(--font-display)', fontSize: '1rem' }}>
                Modo Avanzado · Rutas personalizadas y política de conflictos
              </strong>
              <p style={{ margin: '4px 0 0', color: 'var(--dim)', fontSize: '0.84rem' }}>
                Redirigí categorías hacia la microSD o rutas específicas y definí cómo resolver archivos existentes.
              </p>
            </div>
          </div>

          <div className="setting-row" style={{ marginBottom: 12 }}>
            <div>
              <strong>Al encontrar archivos ya existentes</strong>
              <div style={{ fontSize: '0.8rem', color: 'var(--dim)' }}>Se aplica al recibir paquetes desde Deckstop</div>
            </div>
            <div className="segment-group">
              {(
                [
                  ['newer', 'Conservar más reciente'],
                  ['skip', 'Omitir existentes'],
                  ['overwrite', 'Sobrescribir'],
                ] as const
              ).map(([id, lbl]) => (
                <button
                  key={id}
                  type="button"
                  className={`segment-btn ${prefs?.conflict_policy === id ? 'active' : ''}`}
                  onClick={() => void setConflict(id)}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          {ecosystem && ecosystem.advanced_roots.length > 0 && (
            <div style={{ marginBottom: 12 }}>
              <span style={{ fontSize: '0.8rem', color: 'var(--dim)', display: 'block', marginBottom: 6 }}>
                Ubicaciones habilitadas para envíos avanzados desde Deckstop:
              </span>
              <div className="tech-tags">
                {ecosystem.advanced_roots.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    className="tech-tag"
                    style={{ cursor: 'pointer' }}
                    onClick={() => void openSyncFolder({ path: r.path })}
                  >
                    <FolderOpen size={12} /> {r.label} ({r.path})
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="advanced-route-list">
            {categories.map((cat) => (
              <div key={cat.id} className="advanced-route-row">
                <div style={{ minWidth: 190 }}>
                  <strong>{cat.label}</strong>
                  <div style={{ fontSize: '0.74rem', color: 'var(--dim)' }}>{cat.origin} · {formatBytes(cat.bytes)}</div>
                </div>
                <input
                  type="text"
                  className="deck-text-input"
                  defaultValue={prefs?.custom_routes?.[cat.id] || ''}
                  placeholder={cat.path}
                  onBlur={(e) => {
                    const val = e.target.value.trim();
                    if (val !== (prefs?.custom_routes?.[cat.id] || '')) {
                      void updateCustomRoute(cat.id, val);
                    }
                  }}
                />
                <button
                  type="button"
                  className="console-picker-btn"
                  onClick={() => void openSyncFolder({ category: cat.id })}
                >
                  <FolderOpen size={14} /> Abrir
                </button>
              </div>
            ))}
          </div>

          {sync.received_folders && sync.received_folders.length > 0 && (
            <div style={{ marginTop: 14 }}>
              <strong style={{ fontSize: '0.86rem', fontFamily: 'var(--font-display)' }}>
                Carpetas recibidas manualmente ({sync.received_folders.length})
              </strong>
              <div className="tech-tags" style={{ marginTop: 8 }}>
                {sync.received_folders.map((folder) => (
                  <span key={folder} className="tech-tag">{folder}</span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {ecosystem && ecosystem.storage.some((v) => v.low_space) && (
        <div className="missing-callout" role="status" style={{ marginTop: 12 }}>
          <TriangleAlert size={16} />
          <div>
            <strong>Poco espacio en disco detectado</strong> · Recomendamos dirigir ROMs/Ports grandes a tu microSD en Modo Avanzado.
          </div>
        </div>
      )}
    </section>
  );
}
