import React, { useState } from 'react';
import {
  Cpu,
  ExternalLink,
  FolderOpen,
  HardDrive,
  Layers,
  RefreshCw,
  Save,
  Sparkles,
  Upload,
} from 'lucide-react';
import {
  type EcosystemSummary,
  type Switch2Emulator,
  importLocalBios,
  openExternal,
  openSyncFolder,
  rescanEcosystem,
  saveSyncPrefs,
} from './api';
import { sound } from './audio';
import { L } from './i18n';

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
                {formatBytes(vol.free_bytes)} {L('libres', 'free')}
              </strong>
            </div>
            <div className="storage-bar">
              <div className={`storage-fill ${warnClass}`} style={{ width: `${pct}%` }} />
            </div>
            <div className="storage-foot">
              <span>{formatBytes(vol.used_bytes)} / {formatBytes(vol.total_bytes)} ({pct}%)</span>
              <span>{L('Se puede usar', 'Usable')}: <strong>{formatBytes(vol.usable_bytes)}</strong></span>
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
        showToast(L('Carpetas actualizadas.', 'Folders updated.'));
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
      showToast(nextVal ? L('Se usan las carpetas de EmuDeck.', 'Using the EmuDeck folders.') : L('Se usa la carpeta DeckLibrary.', 'Using the DeckLibrary folder.'));
    }
  };

  if (!ecosystem) {
    return (
      <div className="glass-panel">
        <p style={{ margin: 0, color: 'var(--dim)' }}>{L('Buscando EmuDeck y ES-DE…', 'Looking for EmuDeck and ES-DE…')}</p>
      </div>
    );
  }

  const { emudeck, esde } = ecosystem;

  return (
    <section className="page-enter" key="emudeck">
      <div className="section-head">
        <div>
          <p>{L('Carpetas de juegos, BIOS y partidas que Deck Library usa.', 'Game, BIOS and save folders used by Deck Library.')}</p>
        </div>
        <button type="button" className="btn-tactile btn-accent-glow" disabled={busy} onClick={() => void handleRescan()}>
          <RefreshCw size={15} /> {busy ? L('Buscando…', 'Searching…') : L('Volver a buscar', 'Search again')}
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
              {emudeck.installed ? L('Detectado', 'Found') : L('No detectado', 'Not found')}
            </span>
          </div>
          <div className="eco-path-list">
            <div><span>{L('Raíz:', 'Folder:')}</span><code>{emudeck.root}</code></div>
            <div><span>ROMs:</span><code>{emudeck.roms}</code></div>
            <div><span>{L('Partidas:', 'Saves:')}</span><code>{emudeck.saves}</code></div>
            <div><span>BIOS:</span><code>{emudeck.bios}</code></div>
            <div><span>{L('Texturas:', 'Textures:')}</span><code>{emudeck.texturepacks}</code></div>
          </div>
          <div className="action-row" style={{ marginTop: 4 }}>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ path: emudeck.root })}>
              <FolderOpen size={14} /> {L('Abrir carpeta', 'Open folder')}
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
              {esde.installed ? L('Detectado', 'Found') : L('No detectado', 'Not found')}
            </span>
          </div>
          <div className="eco-path-list">
            <div><span>{L('Raíz:', 'Folder:')}</span><code>{esde.root}</code></div>
            <div><span>{L('Tema activo:', 'Active theme:')}</span><code>{esde.theme || L('Predeterminado', 'Default')}</code></div>
            <div><span>{L('Temas:', 'Themes:')}</span><strong>{esde.themes_count}</strong> · <span>Gamelists:</span><strong>{esde.gamelists_count}</strong> · <span>{L('Colecciones:', 'Collections:')}</span><strong>{esde.collections_count}</strong></div>
            <div><span>{L('Media descargada:', 'Downloaded media:')}</span><code>{esde.media_path || L('Ninguna', 'None')}</code></div>
          </div>
          <div className="action-row" style={{ marginTop: 4 }}>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ path: esde.root })}>
              <FolderOpen size={14} /> {L('Abrir carpeta', 'Open folder')}
            </button>
          </div>
        </div>
      </div>

      <div className="glass-panel" style={{ marginBottom: 16 }}>
        <div className="setting-row">
          <div>
            <strong>{L('Guardar en las carpetas de EmuDeck lo que llega desde la PC', 'Keep files received from the PC in the EmuDeck folders')}</strong>
            <div style={{ fontSize: '0.82rem', color: 'var(--dim)', marginTop: 2 }}>
              {L('Evita tener dos copias de los mismos juegos y partidas.', 'Avoids keeping two copies of the same games and saves.')}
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
        <strong style={{ fontFamily: 'var(--font-display)', fontSize: '0.96rem' }}>{L('Espacio libre', 'Free space')}</strong>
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
          <p>{L(`${installedCount} de ${emulators.length} instalados`, `${installedCount} of ${emulators.length} installed`)}</p>
        </div>
      </div>

      <div className="emu-grid">
        {emulators.map((emu) => (
          <div key={emu.id} className={`glass-panel emu-card ${emu.installed ? 'installed' : ''}`}>
            <div className="eco-card-head">
              <strong>{emu.name}</strong>
              <span className={`eco-pill ${emu.installed ? 'ok' : 'muted'}`}>{emu.source}</span>
            </div>
            <span style={{ fontSize: '0.8rem', color: 'var(--dim)' }}>{emu.systems}</span>
            <code className="emu-cmd">{emu.command || (emu.flatpak_id ? `Flatpak: ${emu.flatpak_id}` : L('Se instala desde EmuDeck o Discover', 'Install it from EmuDeck or Discover'))}</code>
          </div>
        ))}
      </div>

      {switch2Emulators.length > 0 && (
        <>
          <h3 style={{ margin: '20px 0 12px', fontFamily: 'var(--font-display)' }}>{L('Emuladores de Switch 2 en desarrollo', 'Switch 2 emulators in development')}</h3>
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
      showToast(L('Escribir la ruta de la carpeta o del ZIP de BIOS.', 'Type the path of the BIOS folder or ZIP.'));
      return;
    }
    sound.confirmChime();
    setImporting(true);
    try {
      const res = await importLocalBios(sourcePath.trim());
      if (res.ok && res.data) {
        showToast(L(`${res.data.copied} BIOS copiadas (${res.data.skipped} ya estaban).`, `${res.data.copied} BIOS files copied (${res.data.skipped} already there).`));
        setSourcePath('');
        const fresh = await rescanEcosystem();
        if (fresh) onEcosystemChange(fresh);
      } else {
        sound.errorBuzz();
        showToast(res.error || L('No se pudieron importar las BIOS.', 'The BIOS files could not be imported.'));
      }
    } finally {
      setImporting(false);
    }
  };

  if (!ecosystem) {
    return <div className="glass-panel"><p style={{ margin: 0, color: 'var(--dim)' }}>{L('Cargando…', 'Loading…')}</p></div>;
  }

  return (
    <section className="page-enter" key="bios">
      <div className="section-head">
        <div>
          <p>{L('Archivos propios que piden algunos emuladores, y dónde están las partidas.', 'Files of your own that some emulators need, and where saves are.')}</p>
        </div>
      </div>

      <div className="eco-status-grid">
        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Cpu size={19} color="#38bdf8" />
              <strong>BIOS ({ecosystem.bios_summary.origin})</strong>
            </div>
            <span className="eco-pill ok">{ecosystem.bios_summary.files} {L('archivos', 'files')} · {formatBytes(ecosystem.bios_summary.bytes)}</span>
          </div>
          <code className="emu-cmd">{ecosystem.bios_summary.path}</code>
          <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--dim)' }}>
            {L('Copiar las BIOS propias desde una carpeta o un ZIP de la Deck.', 'Copy your own BIOS files from a folder or ZIP on the Deck.')}
          </p>
          <div className="bios-import-row">
            <input
              type="text"
              className="deck-text-input"
              value={sourcePath}
              onChange={(e) => setSourcePath(e.target.value)}
              placeholder="/home/deck/Downloads/bios.zip"
              aria-label={L('Ruta de las BIOS', 'BIOS path')}
            />
            <button type="button" className="btn-tactile btn-accent-glow" disabled={importing} onClick={() => void handleImport()}>
              <Upload size={15} /> {importing ? L('Importando…', 'Importing…') : L('Importar', 'Import')}
            </button>
          </div>
          <div className="action-row">
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'bios' })}>
              <FolderOpen size={14} /> {L('Abrir carpeta', 'Open folder')}
            </button>
          </div>
        </div>

        <div className="glass-panel eco-card">
          <div className="eco-card-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Save size={19} color="#34d399" />
              <strong>{L('Partidas', 'Saves')} ({ecosystem.saves_summary.origin})</strong>
            </div>
            <span className="eco-pill ok">{ecosystem.saves_summary.files} {L('archivos', 'files')} · {formatBytes(ecosystem.saves_summary.bytes)}</span>
          </div>
          <code className="emu-cmd">{ecosystem.saves_summary.path}</code>
          <p style={{ margin: 0, fontSize: '0.82rem', color: 'var(--dim)' }}>
            {L('Carpeta compartida con la PC:', 'Folder shared with the PC:')}
          </p>
          <code className="emu-cmd">{ecosystem.sync_root}</code>
          <div className="action-row">
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'partidas' })}>
              <FolderOpen size={14} /> {L('Abrir partidas', 'Open saves')}
            </button>
            <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: 'sync' })}>
              <FolderOpen size={14} /> {L('Abrir carpeta compartida', 'Open shared folder')}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
