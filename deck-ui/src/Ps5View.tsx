import { useEffect, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { type PortJob, type ToolResult, openExternal, runTool } from './api';
import { sound } from './audio';
import { L } from './i18n';
import { ToolDialog } from './ToolViews';

/** The pages the PS5 serves right now. They are looked for on opening the section and on coming back to the window. */
function Sites({ version }: { version: number }) {
  const [sites, setSites] = useState<NonNullable<ToolResult['sites']>>([]);
  useEffect(() => {
    let alive = true;
    let asking = false;
    const look = async () => {
      if (asking || document.hidden) return;
      asking = true;
      const res = await runTool('ps5-sites', '', 'look', {}, false);
      asking = false;
      if (alive && res.ok) setSites(res.data?.sites ?? []);
    };
    void look();
    document.addEventListener('visibilitychange', look);
    return () => { alive = false; document.removeEventListener('visibilitychange', look); };
  }, [version]);
  if (!sites.length) return null;
  return (
    <div className="ps5-sites" role="group" aria-label={L('Sitios abiertos en la PS5', 'Pages open on the PS5')}>
      <strong>{L('Abiertos en la PS5', 'Open on the PS5')}</strong>
      {sites.map((site) => (
        <button key={site.port} type="button" className="console-picker-btn" onClick={() => { sound.confirmChime(); void openExternal(site.url); }}><ExternalLink size={14} /> {site.name} <small>{site.port}</small></button>
      ))}
    </div>
  );
}

/** What this Deck can copy to a PS5 on the same network, update on it and open from it. The backend describes each page. */
export function Ps5Section({ jobs, onJob, onSeen, onResult }: { jobs: Record<string, PortJob>; onJob: (job: PortJob) => void; onSeen: (job: PortJob) => void; onResult: (result: ToolResult) => void }) {
  const [page, setPage] = useState('ps5-games');
  const [version, setVersion] = useState(0);
  const pages = [['ps5-games', L('Juegos', 'Games')], ['ps5-files', L('BIOS, claves y firmware', 'BIOS, keys and firmware')], ['ps5-saves', L('Partidas', 'Saves')], ['ps5-catalog', L('Instalar', 'Install')], ['ps5-updates', L('Actualizaciones', 'Updates')], ['ps5-sites', L('Sitios', 'Pages')]];
  const scanning = jobs['tool:ps5-sites:']?.status === 'running';
  // The page itself shows how its tasks go, so they need no window or reminder of their own.
  const ended = jobs[`tool:${page}:`];
  useEffect(() => { if (ended && ended.status !== 'running' && ended.seen === false) onSeen(ended); }, [ended, onSeen]);
  return (
    <section className="page-enter ps5-page" key="ps5">
      <Sites version={scanning ? version : version + 0.5} />
      <div className="segment-group" role="group" aria-label={L('Qué hacer con la PS5', 'What to do with the PS5')}>
        {pages.map(([id, label]) => <button key={id} type="button" className={`segment-btn ${page === id ? 'active' : ''}`} aria-pressed={page === id} onClick={() => { sound.confirmChime(); setPage(id); }}>{label}</button>)}
      </div>
      <ToolDialog key={page} inline tool={{ id: page, target: '' }} jobs={jobs} onJob={onJob} onClose={() => undefined} onResult={(result) => { setVersion((v) => v + 1); onResult(result); }} />
    </section>
  );
}
