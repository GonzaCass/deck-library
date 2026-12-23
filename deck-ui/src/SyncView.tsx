import { useEffect, useState } from 'react';
import { CheckCircle2, Download, ExternalLink, FolderOpen, Link2, Link2Off, TriangleAlert } from 'lucide-react';
import { type EcosystemSummary, type SyncStatus, fetchSyncStatus, openExternal, openSyncFolder, revokePairing, saveSyncPrefs, startPairing } from './api';
import { sound } from './audio';
import { StorageBarsCard, formatBytes } from './EcosystemViews';
import { L } from './i18n';

const categoryName = (id: string, fallback: string) => ({
  sync: L('Carpeta compartida', 'Shared folder'),
  partidas: L('Partidas', 'Saves'),
  bios: 'BIOS',
  roms: L('Juegos', 'Games'),
  ports: 'Ports',
  configuraciones: L('Configuraciones', 'Settings'),
  emuladores: L('Ajustes de emuladores', 'Emulator settings'),
  texturas: L('Texturas y mods', 'Textures and mods'),
  themes: L('Temas', 'Themes'),
}[id] ?? fallback);

/** Linking with the PC, what is arriving, and where it is kept. What to send is chosen on the PC. */
export function SyncSection({ sync, ecosystem, onSyncChange, onEcosystemChange, showToast }: {
  sync: SyncStatus; ecosystem: EcosystemSummary | null; onSyncChange: (next: SyncStatus) => void; onEcosystemChange: (next: EcosystemSummary) => void; showToast: (msg: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const linking = Boolean(sync.pairing_code) && !sync.paired;

  useEffect(() => {
    const id = window.setInterval(async () => {
      const next = await fetchSyncStatus();
      if (next) onSyncChange(next);
    }, 2500);
    return () => window.clearInterval(id);
  }, [onSyncChange]);

  const link = async () => {
    sound.confirmChime();
    setBusy(true);
    const next = await startPairing();
    setBusy(false);
    if (next) onSyncChange(next);
  };
  const unlink = async () => {
    setAsking(false);
    const next = await revokePairing();
    if (next) onSyncChange(next);
    showToast(L('PC desvinculada.', 'PC unlinked.'));
  };
  const changeRoute = async (id: string, value: string) => {
    if (!ecosystem || value === (ecosystem.sync_prefs.custom_routes[id] || '')) return;
    const routes = { ...ecosystem.sync_prefs.custom_routes };
    if (value) routes[id] = value; else delete routes[id];
    const res = await saveSyncPrefs({ custom_routes: routes });
    if (res.ok && res.data) onEcosystemChange(res.data);
    showToast(res.ok ? L('Carpeta guardada.', 'Folder saved.') : res.error || L('No se pudo guardar.', 'Could not be saved.'));
  };
  const transfer = sync.transfer;
  const percent = transfer?.total ? Math.round((transfer.done / transfer.total) * 100) : 0;

  return (
    <section className="page-enter sync-page" key="sync">
      {sync.error && <div className="port-job error" role="alert"><TriangleAlert size={16} /> <span>{sync.error}</span></div>}
      {!sync.paired ? (
        <div className="sync-link">
          <h2>{L('Vincular con la PC', 'Link with the PC')}</h2>
          <ol className="sync-steps">
            <li>
              <span>{L('En la PC con Windows, abrir Deckstop y entrar en Steam Deck.', 'On the Windows PC, open Deckstop and go to Steam Deck.')}</span>
              <button type="button" className="console-picker-btn" onClick={() => void openExternal('https://github.com/GonzaCass/deckstop/releases')}><ExternalLink size={14} /> {L('Descargar Deckstop', 'Download Deckstop')}</button>
            </li>
            <li>
              <span>{L('Generar el código en esta Deck.', 'Generate the code on this Deck.')}</span>
              <button type="button" className="btn-tactile btn-accent-glow" data-first disabled={busy} onClick={() => void link()}><Link2 size={16} /> {linking ? L('Generar otro código', 'Generate another code') : L('Generar código', 'Generate code')}</button>
            </li>
            <li>
              <span>{L('Escribir estos datos en Deckstop. El código vale 10 minutos.', 'Type these into Deckstop. The code lasts 10 minutes.')}</span>
              <dl className="sync-code">
                <div><dt>{L('Dirección', 'Address')}</dt><dd>{linking ? sync.endpoint : '—'}</dd></div>
                <div><dt>{L('Código', 'Code')}</dt><dd>{linking ? sync.pairing_code : '—'}</dd></div>
              </dl>
            </li>
          </ol>
        </div>
      ) : (
        <div className="sync-link">
          <div className="sync-linked">
            <CheckCircle2 size={26} />
            <div>
              <h2>{L('Vinculada con la PC', 'Linked with the PC')}</h2>
              <p>{sync.online ? L('Lista para recibir mientras Deck Library esté abierta.', 'Ready to receive while Deck Library is open.') : L('No está recibiendo. Revisar que la Deck esté conectada a la red de casa.', 'Not receiving. Check that the Deck is on the home network.')}</p>
            </div>
            {asking ? (
              <div className="action-row">
                <button type="button" className="btn-tactile" onClick={() => void unlink()}>{L('Desvincular', 'Unlink')}</button>
                <button type="button" className="btn-tactile" onClick={() => setAsking(false)}>{L('Cancelar', 'Cancel')}</button>
              </div>
            ) : <button type="button" className="console-picker-btn" onClick={() => setAsking(true)}><Link2Off size={14} /> {L('Desvincular la PC', 'Unlink the PC')}</button>}
          </div>
          <ul className="sync-how">
            <li><strong>{L('Juegos y ports', 'Games and ports')}</strong> {L('En Deckstop, abrir el juego y elegir Enviar a Steam Deck. Aparece en Mis juegos.', 'In Deckstop, open the game and choose Send to Steam Deck. It appears in My games.')}</li>
            <li><strong>{L('Seguir una partida', 'Continue a save')}</strong> {L('En Deckstop, Steam Deck, Partidas: elegir la carpeta de cada equipo una sola vez. Funciona en los dos sentidos.', 'In Deckstop, Steam Deck, Saves: choose the folder on each device once. It works both ways.')}</li>
            <li><strong>{L('Carpetas enteras', 'Whole folders')}</strong> {L('En Deckstop, Steam Deck, Sincronizar. Van de la PC a la Deck; de las partidas reemplazadas queda una copia.', 'In Deckstop, Steam Deck, Sync. They go from the PC to the Deck, and replaced saves keep a copy.')}</li>
          </ul>
        </div>
      )}
      {(transfer?.active || transfer?.last_received) && (
        <div className="port-job" role="status">
          <Download size={16} />
          <span>{transfer.active ? `${L('Recibiendo', 'Receiving')} ${percent} % · ${formatBytes(transfer.done)} / ${formatBytes(transfer.total)}` : `${L('Último recibido', 'Last received')}: ${transfer.last_received}`}</span>
        </div>
      )}

      {ecosystem && (
        <>
          <div className="row-head"><h2>{L('Espacio en la Deck', 'Space on the Deck')}</h2></div>
          <StorageBarsCard ecosystem={ecosystem} />
          <details className="sync-routes">
            <summary>{L('Dónde se guarda lo que llega', 'Where received files are kept')}</summary>
            {ecosystem.emudeck.installed && (
              <label className="setting-row">
                <span>{L('Usar las carpetas de EmuDeck', 'Use the EmuDeck folders')}</span>
                <input type="checkbox" checked={ecosystem.sync_prefs.prefer_emudeck} onChange={async (e) => {
                  const res = await saveSyncPrefs({ prefer_emudeck: e.target.checked });
                  if (res.ok && res.data) onEcosystemChange(res.data);
                }} />
              </label>
            )}
            {ecosystem.categories.map((cat) => (
              <div key={cat.id} className="sync-route">
                <strong>{categoryName(cat.id, cat.label)}</strong>
                <input key={cat.path} type="text" className="deck-text-input" aria-label={`${L('Carpeta de', 'Folder for')} ${categoryName(cat.id, cat.label)}`} defaultValue={ecosystem.sync_prefs.custom_routes[cat.id] || ''} placeholder={cat.path} onBlur={(e) => void changeRoute(cat.id, e.target.value.trim())} />
                <button type="button" className="console-picker-btn" onClick={() => void openSyncFolder({ category: cat.id })}><FolderOpen size={14} /> {L('Abrir', 'Open')}</button>
              </div>
            ))}
          </details>
        </>
      )}
    </section>
  );
}
