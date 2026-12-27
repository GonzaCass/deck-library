import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUp, Check, Download, ExternalLink, File, Folder, FolderOpen, Play, RefreshCw, TriangleAlert, X } from 'lucide-react';
import {
  type CatalogPage, type CatalogPort, type FolderListing, type NativePort, type PortAvailability, type PortDetailData, type PortJob, type PortSetup,
  browseFiles, cancelPort, checkPortAvailability, fetchCatalog, fetchPortSetup, openExternal, openSyncFolder, portCoverSrc, usePortFile,
} from './api';
import { sound } from './audio';
import { ConsoleIcon, platformAccent } from './ConsoleBadge';
import { type OpenTool, ToolList } from './ToolViews';
import { focusFirst } from './focus';
import { L } from './i18n';
import { ConsolePicker, PortCoverThumb } from './parts';

export type PortTab = 'new' | 'all' | 'installed';
const PAGE = 60;
const RECENT = 30 * 86400;

export const portTitle = (port: CatalogPort) => port.game_title || port.name;
/** What tells this port apart from others of the same game: 'Grand Theft Auto VI · ViceLauncher' gives 'ViceLauncher'. */
export function portVariant(port: CatalogPort): string {
  const title = portTitle(port);
  if (port.name === title) return '';
  const rest = port.name.startsWith(title) ? port.name.slice(title.length).replace(/^[\s·:–-]+/, '').trim() : port.name;
  // 'Game (Project)' gives 'Project'; a parenthesis that closes one inside the name stays.
  return /^\([^()]*\)$/.test(rest) ? rest.slice(1, -1) : rest;
}
export function portUrl(repository: string): string {
  return repository.startsWith('web/longshot') ? 'https://git.magicbean.dev/MagicBeanDev/Longshot' : `https://github.com/${repository}`;
}

const SYSTEMS: Record<string, [string, string]> = {
  'Linux ARM': ['Linux con procesador ARM', 'Linux on ARM processors'], 'Windows ARM': ['Windows con procesador ARM', 'Windows on ARM processors'],
};
function systemList(systems: string[]): string {
  const names = systems.map((name) => (SYSTEMS[name] ? L(...SYSTEMS[name]) : name));
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} ${L('y', 'and')} ${names[names.length - 1]}` : names[0] ?? '';
}

/** A few words for the card. */
function availabilityLabel({ status }: PortAvailability): string {
  switch (status) {
    case 'web': return L('Se descarga desde su web', 'Download from its website');
    case 'moved': return L('Se mudó', 'Moved');
    case 'build': return L('Hay que armarlo', 'Has to be built');
    case 'earlier': return L('Versión anterior', 'Earlier version');
    case 'systems': return L('No es para Steam Deck', 'Not for Steam Deck');
    case 'none': case 'paused': case 'retired': case 'gone': return L('Sin descargas', 'No downloads');
    default: return L('No se puede instalar', 'Cannot be installed');
  }
}

/** One or two short sentences: what happens with this port. */
function availabilityText({ status, tag, use, systems }: PortAvailability): string {
  switch (status) {
    case 'web': return L('El proyecto lo ofrece en su propia web. Deck Library no lo instala.', 'The project offers it on its own website. Deck Library does not install it.');
    case 'moved': return L('El proyecto continúa en otro lugar.', 'The project continues elsewhere.');
    case 'build': return L('No hay un paquete listo. Se puede armar en la Deck con una copia propia, siguiendo los pasos.', 'There is no ready package. It can be built on the Deck from your own copy, following the steps.');
    case 'earlier': return L(`La última versión (${tag}) no trae un paquete para Steam Deck. La ${use} sí, y queda fija: no se actualiza sola.`, `The latest version (${tag}) has no package for Steam Deck. ${use} does, and it stays: it does not update on its own.`);
    case 'installer': return L('Solo trae un instalador de Windows, que Deck Library no puede usar.', 'It only has a Windows installer, which Deck Library cannot use.');
    case 'systems': return L(`Solo hay versión para ${systemList(systems ?? [])}.`, `It is only available for ${systemList(systems ?? [])}.`);
    case 'files': return L('Los archivos que publica no se pueden instalar en Steam Deck.', 'The files it publishes cannot be installed on Steam Deck.');
    case 'source': return L('Publica el código, sin un programa listo para usar.', 'It publishes its code, without a ready-to-use program.');
    case 'windows-source': return L('No hay un paquete listo, y el proyecto solo se puede compilar para Windows.', 'There is no ready package, and the project can only be built for Windows.');
    case 'unfinished': return L('Está en desarrollo y todavía no se puede jugar.', 'It is in development and cannot be played yet.');
    case 'study': return L('Es un estudio del código original, no un juego para jugar.', 'It is a study of the original code, not a playable game.');
    case 'paused': return L('El proyecto pausó sus descargas.', 'The project has paused its downloads.');
    case 'retired': return L('El proyecto fue retirado por su autor.', 'Its author has taken the project down.');
    case 'gone': return L('El repositorio ya no está disponible.', 'The repository is no longer available.');
    default: return L('No publica descargas por ahora.', 'It has no downloads for now.');
  }
}

export function PortCard({ port, job, onOpen }: { port: CatalogPort; job?: PortJob; onOpen: (port: CatalogPort) => void }) {
  const title = portTitle(port);
  const isNew = (port.date ?? 0) > Date.now() / 1000 - RECENT;
  const waiting = job?.status === 'needs_files';
  return (
    <button type="button" className="port-card-rich port-card-button" style={{ ['--card-accent' as string]: platformAccent(port.platform) }} onClick={() => onOpen(port)}>
      <PortCoverThumb title={title} platform={port.platform} src={portCoverSrc(port)} />
      <span className="port-card-body">
        <span className="port-platform-label"><ConsoleIcon platform={port.platform} size={14} /> {port.platform === 'Otros' ? L('Otros', 'Other') : port.platform}</span>
        <strong className="port-card-title">{title}</strong>
        {portVariant(port) && <span className="port-card-name">{portVariant(port)}</span>}
        <span className={`port-card-state ${job?.status === 'running' ? 'busy' : waiting ? 'warn' : port.installed ? 'ok' : port.availability ? 'off' : ''}`}>
          {job?.status === 'running' ? job.message
            : waiting ? L('Falta elegir el juego', 'Choose the game file')
            : port.installed ? L('Instalado', 'Installed')
            : port.availability ? availabilityLabel(port.availability)
            : isNew ? L('Nuevo', 'New') : ''}
        </span>
      </span>
    </button>
  );
}

/** The catalogue: newest first by default, with every console one click away. */
export function PortsSection({ search, onClearSearch, tab, onTab, platform, onPlatform, jobs, version, onOpen }: {
  search: string; onClearSearch: () => void; tab: PortTab; onTab: (tab: PortTab) => void; platform: string; onPlatform: (platform: string) => void;
  jobs: Record<string, PortJob>; version: number; onOpen: (port: CatalogPort) => void;
}) {
  const [page, setPage] = useState<CatalogPage | null>(null);
  const [items, setItems] = useState<CatalogPort[]>([]);
  const [loading, setLoading] = useState(true);
  const [installable, setInstallable] = useState(false);
  const request = useRef(0);

  const load = useCallback(async (offset: number, limit = PAGE) => {
    const id = ++request.current;
    setLoading(true);
    const res = await fetchCatalog({ platform, q: search, show: tab === 'installed' ? 'installed' : installable ? 'installable' : '', sort: tab === 'new' ? 'new' : 'name', offset, limit });
    if (id !== request.current) return;
    if (res) {
      setPage(res);
      setItems((prev) => (offset ? [...prev, ...res.items] : res.items));
    }
    setLoading(false);
  }, [platform, search, tab, installable]);

  useEffect(() => {
    const wait = window.setTimeout(() => void load(0), search ? 180 : 0);
    return () => window.clearTimeout(wait);
  }, [load, search, version]);

  const counts = page?.platform_counts ?? {};
  const consoles = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([name, count]) => ({ name, count }));
  const filtered = platform !== 'All' || Boolean(search);

  return (
    <section className="page-enter" key="ports">
      <div className="toolbar-strip">
        <div className="toolbar-left">
          <div className="segment-group" role="group" aria-label={L('Qué ports mostrar', 'Which ports to show')}>
            {([
              ['new', L('Novedades', 'Newest')],
              ['all', L('Todos', 'All')],
              ['installed', `${L('Instalados', 'Installed')}${page ? ` (${page.installed_count})` : ''}`],
            ] as const).map(([id, label]) => (
              <button key={id} type="button" aria-pressed={tab === id} className={`segment-btn ${tab === id ? 'active' : ''}`} onClick={() => { sound.togglePop(true); onTab(id); }}>{label}</button>
            ))}
          </div>
          <ConsolePicker value={platform} options={consoles} allLabel={L('Todas las consolas', 'All consoles')} onChange={onPlatform} />
          {tab !== 'installed' && (
            <button type="button" className={`console-picker-btn ${installable ? 'active' : ''}`} aria-pressed={installable} onClick={() => { sound.togglePop(!installable); setInstallable(!installable); }}>
              {installable ? <Check size={14} /> : <Download size={14} />} {L('Solo instalables', 'Installable only')}
            </button>
          )}
          {filtered && (
            <button type="button" className="console-picker-btn" onClick={() => { onPlatform('All'); onClearSearch(); }}>
              <X size={14} /> {L('Quitar filtros', 'Clear filters')}
            </button>
          )}
        </div>
        <div className="toolbar-right"><span className="toolbar-count" role="status">{page ? L(`${page.total} ports`, `${page.total} ports`) : ''}</span></div>
      </div>

      {items.length > 0 ? (
        <div className="ports-grid">
          {items.map((port) => <PortCard key={port.repository} port={port} job={jobs[port.repository.toLowerCase()]} onOpen={onOpen} />)}
        </div>
      ) : !loading && (
        <div className="empty-panel">
          <strong>{tab === 'installed' && !filtered ? L('Todavía no hay ports instalados', 'No ports installed yet') : L('No hay ports con esos filtros', 'No ports match these filters')}</strong>
          <button type="button" className="btn-tactile btn-accent-glow" onClick={() => { onPlatform('All'); onClearSearch(); onTab('new'); }}>{L('Ver los más nuevos', 'See the newest')}</button>
        </div>
      )}
      {page && items.length < page.total && items.length > 0 && (
        <button type="button" className="btn-tactile load-more" disabled={loading} onClick={() => void load(items.length)}>
          {loading ? L('Cargando…', 'Loading…') : L(`Mostrar más (${items.length} de ${page.total})`, `Show more (${items.length} of ${page.total})`)}
        </button>
      )}
    </section>
  );
}

/** Choose one file from the Deck, the microSD or a USB drive, without typing a path. */
export function FilePicker({ extensions, onPick, onClose, folder = false, hidden = false, title }: { extensions: string[]; onPick: (path: string) => void; onClose: () => void; folder?: boolean; hidden?: boolean; title?: string }) {
  const [showHidden, setShowHidden] = useState(false);
  const heading = title || (folder ? L('Elegir carpeta', 'Choose a folder') : L('Elegir archivo', 'Choose a file'));
  const [listing, setListing] = useState<FolderListing | null>(null);
  const [error, setError] = useState('');
  const box = useRef<HTMLDivElement>(null);
  const open = useCallback(async (path: string) => {
    setError('');
    const res = await browseFiles(path, extensions, showHidden);
    if (res.ok && res.data) setListing(res.data);
    else setError(res.error || L('No se pudo abrir la carpeta.', 'The folder could not be opened.'));
  }, [extensions, showHidden]);
  const here = useRef('');
  here.current = listing?.path ?? '';
  useEffect(() => { void open(here.current); }, [open]);
  useEffect(() => { focusFirst(box.current?.querySelector('.picker-list') ?? null); }, [listing]);
  return (
    <div className="modal-backdrop picker-backdrop" onClick={(e) => { e.stopPropagation(); onClose(); }}>
      <div className="modal-card" role="dialog" aria-modal="true" aria-label={heading} ref={box} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{heading}</h2>
          <button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button>
        </div>
        <div className="picker-places">
          {listing?.places.map((place) => <button key={place.path} type="button" className="console-picker-btn" onClick={() => void open(place.path)}>{place.name}</button>)}
        </div>
        <code className="picker-path">{listing?.path}</code>
        {error && <span className="locate-error" role="alert">{error}</span>}
        <div className="picker-list">
          {listing?.parent && <button type="button" onClick={() => void open(listing.parent)}><ArrowUp size={16} /> {L('Carpeta anterior', 'Parent folder')}</button>}
          {!folder && listing?.files.map((file) => (
            <button key={file.path} type="button" className="picker-file" data-first onClick={() => onPick(file.path)}><File size={16} /> <span>{file.name}</span> <small>{file.size_gb >= 0.01 ? `${file.size_gb} GB` : ''}</small></button>
          ))}
          {listing?.folders.map((folder) => <button key={folder.path} type="button" onClick={() => void open(folder.path)}><Folder size={16} /> <span>{folder.name}</span></button>)}
          {listing && (folder || !listing.files.length) && !listing.folders.length && <p>{folder ? L('No hay más carpetas acá.', 'There are no more folders here.') : L('Esta carpeta no tiene archivos que sirvan.', 'This folder has no usable files.')}</p>}
        </div>
        {folder && <button type="button" className="btn-tactile btn-play-glow" disabled={!listing} onClick={() => listing && onPick(listing.path)}><Check size={16} /> {L('Usar esta carpeta', 'Use this folder')}</button>}
        {hidden && <label className="request-check"><input type="checkbox" checked={showHidden} onChange={() => setShowHidden(!showHidden)} /> {L('Mostrar carpetas ocultas', 'Show hidden folders')}</label>}
        {!folder && extensions[0] !== '*' && <small className="picker-hint">{L('Se muestran archivos', 'Showing files of type')} {extensions.map((e) => e.toUpperCase()).join(', ') || L('de juegos', 'game')}</small>}
      </div>
    </div>
  );
}

/** In place of Install: why not, and the most useful step there is. */
function Unavailable({ value, onInstall, onOpenPort, onGuide }: { value: PortAvailability; onGuide: () => void; onInstall: (version?: string) => void; onOpenPort: (repository: string) => void }) {
  const { status, url, use, alternative } = value;
  const own = status === 'build' || status === 'web';
  const linkText = status === 'moved' ? L('Ver el proyecto nuevo', 'See the new project') : L('Abrir su web', 'Open its website');
  return (
    <>
      <p className="port-unavailable"><TriangleAlert size={16} /> <span>{availabilityText(value)}{alternative && status !== 'moved' && ` ${L('Hay otro port de este juego que se puede instalar.', 'Another port of this game can be installed.')}`}</span></p>
      <div className="action-row">
        {status === 'earlier' && use && <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => onInstall(use)}><Download size={18} /> {L('Instalar', 'Install')} {use}</button>}
        {alternative && <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => onOpenPort(alternative.repository)}><Download size={18} /> {L('Ver', 'See')} {alternative.name}</button>}
        {own && <button type="button" className={`btn-tactile ${alternative ? '' : 'btn-play-glow btn-big'}`} data-first={alternative ? undefined : ''} onClick={onGuide}><Folder size={16} /> {L('Instalar por mi cuenta', 'Install it myself')}</button>}
        {url && !own && <button type="button" className={`btn-tactile ${alternative ? '' : 'btn-accent-glow'}`} data-first={alternative ? undefined : ''} onClick={() => void openExternal(url)}><ExternalLink size={16} /> {linkText}</button>}
      </div>
    </>
  );
}

/** One port: what it is, the single next step, and everything else below. */
export function PortPage({ port, job, version, onClose, onInstall, onPlay, onJob, onOpenGame, onOpenPort, onTool }: {
  port: PortDetailData; job?: PortJob; version: number; onClose: () => void; onInstall: (version?: string) => void; onPlay: (gameId: string) => void; onOpenPort: (repository: string) => void; onJob: (job: PortJob) => void; onOpenGame: (gameId: string) => void; onTool: (tool: OpenTool) => void;
}) {
  const [setup, setSetup] = useState<PortSetup | null>(null);
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState('');
  const running = job?.status === 'running';
  const [blocked, setBlocked] = useState<PortAvailability | null>(port.availability ?? null);
  useEffect(() => {
    setBlocked(port.availability ?? null);
    if (!port.availability || port.installed) return;
    let alive = true;
    void checkPortAvailability(port.repository).then((value) => { if (alive && value) setBlocked(value.availability); });
    return () => { alive = false; };
  }, [port.repository, port.availability, port.installed]);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (running) return;
    let alive = true;
    void fetchPortSetup(port.repository).then((value) => { if (alive && value) setSetup(value); });
    return () => { alive = false; };
  }, [port.repository, running, version]);
  useEffect(() => { if (setup && !running) focusFirst(box.current); }, [setup, running]);

  const use = async (path: string) => {
    setPicking(false); setError('');
    const res = await usePortFile(port.repository, path);
    if (res.ok && res.data) onJob(res.data);
    else setError(res.error || L('No se pudo usar ese archivo.', 'That file could not be used.'));
  };
  const state = setup?.state;
  const gameId = setup?.game_id || port.game_id || '';
  const step = running ? 0 : state === 'not_installed' || state === 'missing' ? 1 : state === 'needs_files' || state === 'needs_prepare' ? 2 : state ? 3 : 0;
  const play = (
    <button type="button" className="btn-tactile btn-play-glow btn-big" data-first disabled={!gameId} onClick={() => onPlay(gameId)}><Play size={18} fill="currentColor" /> {L('Jugar', 'Play')}</button>
  );

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card port-page" role="dialog" aria-modal="true" aria-label={portTitle(port)} ref={box} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <span className="port-platform-label"><ConsoleIcon platform={port.platform} size={16} /> {port.platform === 'Otros' ? L('Otros', 'Other') : port.platform}{port.installed_tag && ` · ${port.installed_tag}`}</span>
          <button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button>
        </div>
        <div className="modal-hero">
          <PortCoverThumb title={portTitle(port)} platform={port.platform} src={portCoverSrc(port)} />
          <div className="port-page-info">
            <h2>{portTitle(port)}</h2>
            {portVariant(port) && <span className="port-card-name">{portVariant(port)}</span>}
            <p>{port.note || port.description}</p>
            {!(blocked && state === 'not_installed' && blocked.status !== 'earlier') && <ol className="port-steps" aria-label={L('Pasos', 'Steps')}>
              {[L('Instalar', 'Install'), L('Elegir el juego original', 'Choose the original game'), L('Jugar', 'Play')].map((label, i) => (
                <li key={label} className={step > i + 1 ? 'done' : step === i + 1 ? 'now' : ''} aria-current={step === i + 1 ? 'step' : undefined}>{step > i + 1 ? <Check size={13} /> : <span>{i + 1}</span>} {label}</li>
              ))}
            </ol>}
          </div>
        </div>

        {job && (running || job.status === 'error') && (
          <div className={`port-job ${job.status}`} role="status">
            {running ? <RefreshCw size={16} className="spin" /> : <TriangleAlert size={16} />}
            <span>{job.message}</span>
            {running && <button type="button" className="console-picker-btn" onClick={() => void cancelPort(port.repository)}>{L('Cancelar', 'Cancel')}</button>}
          </div>
        )}
        {error && <div className="port-job error" role="alert"><TriangleAlert size={16} /> <span>{error}</span></div>}

        {!running && (state === 'not_installed' || state === 'missing') && (
          <div className="port-next">
            {state === 'missing' && <p>{L('La carpeta de este port ya no está en la Deck. Las partidas guardadas fuera de esa carpeta se conservan.', 'This port\'s folder is no longer on the Deck. Saves kept outside that folder are not affected.')}</p>}
            {blocked && state === 'not_installed' ? <Unavailable value={blocked} onInstall={onInstall} onOpenPort={onOpenPort} onGuide={() => onTool({ id: 'own', target: port.repository })} /> : <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => onInstall()}><Download size={18} /> {state === 'missing' ? L('Volver a instalar', 'Install again') : L('Instalar', 'Install')}</button>}
          </div>
        )}
        {!running && state === 'needs_files' && setup && (
          <div className="port-next">
            <h3>{setup.key === 'bios' ? L('Falta la BIOS', 'BIOS missing') : L('Elegir el juego original', 'Choose the original game')}</h3>
            {setup.key !== 'bios' && setup.extensions.length > 0 && <p>{L('El port usa un archivo', 'The port uses a file of type')} {setup.extensions.map((e) => `.${e}`).join(', ')}{L(' de una copia propia. Al elegirlo, se copia solo a la carpeta correcta.', ' from your own copy. Once chosen, it is copied to the right folder.')}</p>}
            {setup.needs.filter((n) => n.ok !== true).map((n) => <p key={n.key}>{n.text}</p>)}
            {setup.candidates.length > 0 && <p>{setup.convert ? L('Encontrado en la Deck. Se extrae una copia para el port y el archivo original no cambia:', 'Found on the Deck. A copy is extracted for the port and the original file does not change:') : L('Encontrado en la Deck:', 'Found on the Deck:')}</p>}
            {setup.candidates.map((file, i) => (
              <button key={file.path} type="button" className="port-candidate" data-first={i === 0 ? '' : undefined} onClick={() => void use(file.path)}>
                <span><strong>{file.name}</strong><small>{file.path}</small></span>
                <span className="port-candidate-use">{file.size_gb ? `${file.size_gb} GB · ` : ''}{L('Usar', 'Use')}</span>
              </button>
            ))}
            <div className="action-row">
              <button type="button" className="btn-tactile btn-accent-glow" data-first onClick={() => setPicking(true)}><File size={16} /> {L('Elegir archivo', 'Choose a file')}</button>
              {setup.folder && setup.key === 'media' && <button type="button" className="btn-tactile" onClick={() => void openSyncFolder({ path: setup.folder })}><FolderOpen size={16} /> {L('Abrir la carpeta del port', 'Open the port folder')}</button>}
            </div>
            {setup.help && <details><summary>{L('Qué dicen las instrucciones del port', 'What the port\'s instructions say')}</summary><p>{setup.help}</p></details>}
          </div>
        )}
        {!running && state === 'needs_prepare' && (
          <div className="port-next">
            <p>{L('Los archivos están. Falta preparar el juego; puede tardar varios minutos.', 'The files are here. The game still has to be prepared, which can take several minutes.')}</p>
            <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => void use('')}><RefreshCw size={18} /> {L('Preparar el juego', 'Prepare the game')}</button>
          </div>
        )}
        {!running && state === 'asks' && setup && (
          <div className="port-next">
            <p>{L('Al abrirlo por primera vez, el port pide el archivo del juego original.', 'The first time it opens, the port asks for the original game file.')}{setup.candidates.length > 0 && ` ${L('Está en:', 'It is at:')}`}</p>
            {setup.candidates.slice(0, 3).map((file) => <code key={file.path} className="picker-path">{file.path}</code>)}
            {play}
          </div>
        )}
        {!running && state === 'ready' && <div className="port-next">{setup?.note && <p className="port-note">{setup.note}</p>}{play}</div>}

        <div className="action-row port-page-more">
          {(state === 'ready' || state === 'asks' || state === 'needs_files' || state === 'needs_prepare') && (
            <button type="button" className="btn-tactile" disabled={running} onClick={() => onInstall()}><Download size={15} /> {L('Actualizar o reinstalar', 'Update or reinstall')}</button>
          )}
          {gameId && <button type="button" className="btn-tactile" onClick={() => onOpenGame(gameId)}>{L('Ajustes del juego', 'Game settings')}</button>}
          {blocked?.status !== 'gone' && <button type="button" className="btn-tactile" onClick={() => void openExternal(portUrl(port.repository))}><ExternalLink size={15} /> {L('Página del proyecto', 'Project page')}</button>}
        </div>
        <ToolList scope="port" target={port.repository} version={version} onOpen={onTool} />
      </div>
      {picking && setup && <FilePicker extensions={setup.extensions} onPick={(path) => void use(path)} onClose={() => setPicking(false)} />}
    </div>
  );
}

/** On an emulated game: the native port of the same game, if there is one. */
export function NativePortPanel({ ports, onPlay, onInstall, onOpen }: { ports: NativePort[]; onPlay: (gameId: string) => void; onInstall: (port: NativePort) => void; onOpen: (repository: string) => void }) {
  if (!ports.length) return null;
  return (
    <div className="native-port">
      <strong>{L('Este juego también tiene port nativo', 'This game also has a native port')}</strong>
      <span>{L('El port usa este mismo archivo; la versión del emulador se conserva.', 'The port uses this same file, and the emulator version stays.')}</span>
      {ports.map((port) => (
        <div key={port.repository} className="native-port-row">
          <button type="button" className="native-port-name" onClick={() => onOpen(port.repository)}>{port.name}</button>
          {port.working
            ? <button type="button" className="btn-tactile btn-play-glow" onClick={() => onPlay(port.game_id)}><Play size={15} fill="currentColor" /> {L('Jugar con el port', 'Play with the port')}</button>
            : <button type="button" className="btn-tactile btn-accent-glow" onClick={() => onInstall(port)}><Download size={15} /> {port.installed ? L('Volver a instalar', 'Install again') : L('Instalar y usar este juego', 'Install and use this game')}</button>}
        </div>
      ))}
    </div>
  );
}
