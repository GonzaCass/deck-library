import { useCallback, useEffect, useRef, useState } from 'react';
import { Bug, ExternalLink, Inbox, LogOut, MessageSquarePlus, RefreshCw, TriangleAlert, UserRound, X } from 'lucide-react';
import { type CommunityOverview, type GameCrash, type GameItem, type RequestRow, community, fetchCommunity, openExternal } from './api';
import { sound } from './audio';
import { focusFirst } from './focus';
import { L } from './i18n';

type View = 'new' | 'mine' | 'inbox' | 'report';
type Notify = (message: string) => void;

const STATE_TONES: Record<string, string> = { new: 'new', investigating: 'busy', fixed: 'ok', declined: 'warn' };

function StateBadge({ state, overview }: { state: string; overview: CommunityOverview }) {
  return <span className={`request-state ${STATE_TONES[state] ?? ''}`}>{overview.states.find((s) => s.id === state)?.label ?? state}</span>;
}

/** Ask for a port or a game. Only what the server needs to answer: what, where and why. */
function NewRequest({ overview, start, onSent, onLogin }: { overview: CommunityOverview; start?: GameItem | null; onSent: () => void; onLogin: () => void }) {
  const kind = start ? (start.kind === 'port' ? 'port' : start.kind === 'emulated' ? 'emulated' : 'native') : 'emulated';
  const [category, setCategory] = useState(kind);
  const [title, setTitle] = useState(start?.name ?? '');
  const [platform, setPlatform] = useState(overview.platforms.some((p) => p.id === start?.platform) ? start!.platform : 'Otra');
  const [repository, setRepository] = useState(start?.repository ? `https://github.com/${start.repository}` : '');
  const [details, setDetails] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState<{ id: string; followed: boolean } | null>(null);
  const kinds: Array<[string, string, string]> = [
    ['emulated', L('Un juego', 'A game'), L('Que se agregue el port de un juego o que funcione mejor.', 'Add the port of a game, or make it work better.')],
    ['port', L('Un port de GitHub', 'A port from GitHub'), L('Que se agregue o se revise un proyecto que ya existe.', 'Add or review a project that already exists.')],
    ['native', L('Un juego de PC', 'A PC game'), L('Un arreglo o un perfil para jugarlo en la Deck.', 'A fix or a profile to play it on the Deck.')],
    ['minecraft', 'Minecraft', L('Una instancia o un conjunto de mods.', 'An instance or a mod pack.')],
  ];
  const send = async () => {
    setBusy(true); setError('');
    const res = await community<{ id: string; followed: boolean }>('request', { category, title, platform, repository, details });
    setBusy(false);
    if (res.ok && res.data) { sound.confirmChime(); setSent(res.data); onSent(); } else { sound.errorBuzz(); setError(res.error ?? ''); }
  };
  if (sent) return (
    <div className="request-form" role="status">
      <h2>{L('Solicitud enviada', 'Request sent')}</h2>
      <p>{L('Número', 'Number')}: <code>{sent.id}</code></p>
      <p>{sent.followed ? L('La respuesta va a aparecer en Mis solicitudes.', 'The answer will appear in My requests.') : L('Se envió sin cuenta: no se puede seguir desde la app.', 'It was sent without an account, so it cannot be followed from the app.')}</p>
      <button type="button" className="btn-tactile" data-first onClick={() => { setSent(null); setTitle(''); setDetails(''); setRepository(''); }}>{L('Pedir otra cosa', 'Ask for something else')}</button>
    </div>
  );
  return (
    <form className="request-form" onSubmit={(e) => { e.preventDefault(); void send(); }}>
      <div className="request-kinds" role="radiogroup" aria-label={L('Qué se pide', 'What you are asking for')}>
        {kinds.map(([id, label, text]) => (
          <button key={id} type="button" role="radio" aria-checked={category === id} className={category === id ? 'active' : ''} onClick={() => { sound.togglePop(true); setCategory(id); }}><strong>{label}</strong><small>{text}</small></button>
        ))}
      </div>
      <div className="tool-field">
        <label className="tool-label" htmlFor="request-title">{L('Nombre del juego', 'Game name')}</label>
        <input id="request-title" className="tool-input" value={title} maxLength={120} required onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="tool-field">
        <label className="tool-label" htmlFor="request-platform">{L('Consola', 'Console')}</label>
        <select id="request-platform" className="tool-input" value={platform} onChange={(e) => setPlatform(e.target.value)}>{overview.platforms.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select>
      </div>
      {category === 'port' && (
        <div className="tool-field">
          <label className="tool-label" htmlFor="request-repository">{L('Dirección del proyecto', 'Project address')}</label>
          <input id="request-repository" className="tool-input" value={repository} placeholder="https://github.com/autor/proyecto" required onChange={(e) => setRepository(e.target.value)} />
        </div>
      )}
      <div className="tool-field">
        <label className="tool-label" htmlFor="request-details">{L('Qué hace falta', 'What is needed')}</label>
        <textarea id="request-details" className="tool-input" rows={4} maxLength={2000} value={details} required onChange={(e) => setDetails(e.target.value)} />
        <small>{L('Sin archivos ni enlaces de descarga de juegos.', 'No files or game download links.')}</small>
      </div>
      {!overview.account.login && (
        <p className="tool-info">{L('Se puede enviar sin cuenta. Para recibir la respuesta en la app hay que iniciar sesión.', 'It can be sent without an account. To get the answer in the app, sign in.')} <button type="button" className="text-link" onClick={onLogin}>{L('Iniciar sesión', 'Sign in')}</button></p>
      )}
      {error && <div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{error}</span></div>}
      <button type="submit" className="btn-tactile btn-play-glow btn-big" disabled={busy}>{busy ? L('Enviando…', 'Sending…') : L('Enviar solicitud', 'Send request')}</button>
    </form>
  );
}

function MyRequests({ overview, onNew, onLogin }: { overview: CommunityOverview; onNew: () => void; onLogin: () => void }) {
  if (!overview.account.login) return (
    <div className="empty-panel"><strong>{L('Iniciar sesión para ver las respuestas', 'Sign in to read the answers')}</strong><button type="button" className="btn-tactile btn-accent-glow" onClick={onLogin}><UserRound size={16} /> {L('Iniciar sesión', 'Sign in')}</button></div>
  );
  if (!overview.mine.length) return (
    <div className="empty-panel"><strong>{L('Todavía no hay solicitudes de esta cuenta', 'This account has no requests yet')}</strong><button type="button" className="btn-tactile btn-accent-glow" onClick={onNew}>{L('Pedir un juego', 'Ask for a game')}</button></div>
  );
  return (
    <div className="request-list">
      {overview.mine.map((row) => (
        <article key={row.id} className={row.unread ? 'unread' : ''}>
          <header><strong>{row.title}</strong><StateBadge state={row.state} overview={overview} /></header>
          <small>{overview.categories.find((c) => c.id === row.category)?.label} · {row.platform} · {row.id}</small>
          {(row.replies ?? []).map((reply, i) => <blockquote key={i}><StateBadge state={reply.state} overview={overview} /> {reply.note}</blockquote>)}
          {!row.replies?.length && <p>{row.note || L('Pendiente de revisión.', 'Waiting for review.')}</p>}
        </article>
      ))}
    </div>
  );
}

/** The administrator's inbox: read, answer, change the state or delete. */
function InboxView({ overview, reload, notify }: { overview: CommunityOverview; reload: () => Promise<void>; notify: Notify }) {
  const [filter, setFilter] = useState('open');
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [states, setStates] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState('');
  const [deleting, setDeleting] = useState('');
  const [error, setError] = useState('');
  const [diagnostic, setDiagnostic] = useState<{ title: string; content: string } | null>(null);
  const open = (row: RequestRow) => row.state === 'new' || row.state === 'investigating';
  const rows = overview.inbox.filter((row) => (filter === 'all' ? true : filter === 'open' ? open(row) : row.state === filter));
  const act = async (row: RequestRow, name: string, body: object, message: string) => {
    setBusy(row.id); setError('');
    const res = await community(name, { id: row.id, ...body });
    setBusy('');
    if (!res.ok) { sound.errorBuzz(); setError(res.error ?? ''); return; }
    sound.confirmChime(); notify(message); setDeleting('');
    setDrafts((d) => ({ ...d, [row.id]: '' }));
    setStates((s) => { const next = { ...s }; delete next[row.id]; return next; });
    await reload();
  };
  const filters: Array<[string, string]> = [['open', L('Por responder', 'To answer')], ...overview.states.map((s) => [s.id, s.label] as [string, string]), ['all', L('Todas', 'All')]];
  return (
    <>
      <div className="segment-group request-filter" role="group" aria-label={L('Qué solicitudes mostrar', 'Which requests to show')}>
        {filters.map(([id, label]) => <button key={id} type="button" aria-pressed={filter === id} className={`segment-btn ${filter === id ? 'active' : ''}`} onClick={() => setFilter(id)}>{label}</button>)}
      </div>
      {error && <div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{error}</span></div>}
      {!rows.length && <div className="empty-panel"><strong>{L('No hay solicitudes acá', 'No requests here')}</strong></div>}
      <div className="request-list">
        {rows.map((row) => {
          const state = states[row.id] ?? row.state;
          const note = drafts[row.id] ?? '';
          return (
            <article key={row.id} className={row.state === 'new' ? 'unread' : ''} aria-label={row.title}>
              <header><strong>{row.title}</strong><StateBadge state={row.state} overview={overview} /></header>
              <small>{overview.categories.find((c) => c.id === row.category)?.label} · {row.platform} · {row.login ? `${L('de', 'from')} ${row.login}` : L('sin cuenta', 'no account')} · {row.id}</small>
              {row.repository && <button type="button" className="text-link" onClick={() => void openExternal(row.repository!)}><ExternalLink size={13} /> {row.repository}</button>}
              {row.details && <p>{row.details}</p>}
              {row.note && <blockquote>{L('Última respuesta', 'Last answer')}: {row.note}</blockquote>}
              <div className="tool-field">
                <label className="tool-label" htmlFor={`note-${row.id}`}>{L('Respuesta', 'Answer')}</label>
                <textarea id={`note-${row.id}`} className="tool-input" rows={2} value={note} onChange={(e) => setDrafts((d) => ({ ...d, [row.id]: e.target.value }))} />
              </div>
              <div className="action-row">
                <select className="tool-input" aria-label={L('Estado', 'State')} value={state} onChange={(e) => setStates((s) => ({ ...s, [row.id]: e.target.value }))}>{overview.states.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
                <button type="button" className="btn-tactile btn-play-glow" disabled={busy === row.id || (state === row.state && !note.trim())} onClick={() => void act(row, 'answer', { state, note }, L('Respuesta enviada', 'Answer sent'))}>{L('Enviar', 'Send')}</button>
                {row.report_id && <button type="button" className="btn-tactile" onClick={async () => {
                  const res = await community<{ content: string }>('diagnostic', { id: row.id });
                  if (res.ok && res.data) setDiagnostic({ title: row.title, content: res.data.content }); else setError(res.error ?? '');
                }}>{L('Ver diagnóstico', 'View diagnostics')}</button>}
                {deleting === row.id
                  ? <><button type="button" className="btn-tactile" onClick={() => setDeleting('')}>{L('Cancelar', 'Cancel')}</button><button type="button" className="btn-tactile btn-danger" onClick={() => void act(row, 'delete', {}, L('Solicitud borrada', 'Request deleted'))}>{L('Borrar para siempre', 'Delete forever')}</button></>
                  : <button type="button" className="btn-tactile" onClick={() => setDeleting(row.id)}>{L('Borrar', 'Delete')}</button>}
              </div>
              {deleting === row.id && <p className="tool-info warn">{L('Se borra del servidor con sus respuestas y su reporte. No se puede deshacer.', 'It is deleted from the server with its answers and its report. This cannot be undone.')}</p>}
            </article>
          );
        })}
      </div>
      {diagnostic && (
        <div className="modal-backdrop" onClick={() => setDiagnostic(null)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label={diagnostic.title} onClick={(e) => e.stopPropagation()}>
            <div className="modal-head"><h2>{diagnostic.title}</h2><button type="button" className="console-picker-btn" data-close onClick={() => setDiagnostic(null)}><X size={14} /> {L('Cerrar', 'Close')}</button></div>
            <pre className="tool-raw tall">{diagnostic.content}</pre>
          </div>
        </div>
      )}
    </>
  );
}

/** Report a problem: write it, read exactly what would be sent, and only then send it. */
function ReportProblem({ library, start, crash, onSent, notify }: { library: GameItem[]; start?: GameItem | null; crash?: GameCrash; onSent: () => void; notify: Notify }) {
  // After a crash the report is already written; the person only adds what they were doing.
  const [title, setTitle] = useState(crash && start ? `${start.name}: ${L('se cierra con un error', 'closes with an error')}`.slice(0, 180) : '');
  const [description, setDescription] = useState(crash ? L(`El juego se cerró solo a los ${crash.seconds} segundos de abrirlo.`, `The game closed by itself ${crash.seconds} seconds after opening it.`) : '');
  const [game, setGame] = useState(start?.id ?? '');
  const [logs, setLogs] = useState(true);
  const [preview, setPreview] = useState<{ content: string; github: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const call = async <T,>(name: string, body: object = {}) => {
    setBusy(true); setError('');
    const res = await community<T>(name, body);
    setBusy(false);
    if (!res.ok) { sound.errorBuzz(); setError(res.error ?? ''); return null; }
    return res.data;
  };
  return (
    <form className="request-form" onSubmit={async (e) => { e.preventDefault(); setPreview(await call('report', { title, description, game, logs })); }}>
      <div className="tool-field"><label className="tool-label" htmlFor="report-title">{L('Qué pasó, en una línea', 'What happened, in one line')}</label><input id="report-title" className="tool-input" value={title} maxLength={180} required onChange={(e) => { setTitle(e.target.value); setPreview(null); }} /></div>
      <div className="tool-field"><label className="tool-label" htmlFor="report-text">{L('Qué se estaba haciendo y qué se esperaba', 'What you were doing and what you expected')}</label><textarea id="report-text" className="tool-input" rows={4} value={description} required onChange={(e) => { setDescription(e.target.value); setPreview(null); }} /></div>
      <div className="tool-field"><label className="tool-label" htmlFor="report-game">{L('Juego (opcional)', 'Game (optional)')}</label>
        <select id="report-game" className="tool-input" value={game} onChange={(e) => { setGame(e.target.value); setPreview(null); }}><option value="">{L('Ninguno: es un problema de Deck Library', 'None: it is a Deck Library problem')}</option>{library.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}</select></div>
      <label className="request-check"><input type="checkbox" checked={logs} onChange={() => { setLogs(!logs); setPreview(null); }} /> {L('Incluir los registros técnicos', 'Include technical logs')}</label>
      <p className="tool-info">{L('Se ocultan rutas personales, correos y claves conocidas. No se envían juegos ni partidas.', 'Personal paths, emails and known keys are hidden. Games and saves are not sent.')}</p>
      {game && logs && <p className="tool-info">{L('Los registros son de la última vez que se abrió el juego. Si se cierra solo, repetir el error y enviar el reporte antes de abrir otro.', 'The logs are from the last time the game was opened. If it closes by itself, repeat the error and send the report before opening another game.')}</p>}
      {error && <div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{error}</span></div>}
      {!preview ? <button type="submit" className="btn-tactile btn-accent-glow btn-big" disabled={busy}>{L('Revisar antes de enviar', 'Review before sending')}</button> : (
        <>
          <strong className="tool-label">{L('Esto es lo que se envía', 'This is what will be sent')}</strong>
          <pre className="tool-raw tall">{preview.content}</pre>
          <div className="action-row">
            <button type="button" className="btn-tactile btn-play-glow" disabled={busy} onClick={async () => { const res = await call<{ id: string }>('report-send'); if (res) { sound.confirmChime(); notify(`${L('Reporte enviado. Número', 'Report sent. Number')}: ${res.id}`); setPreview(null); setTitle(''); setDescription(''); onSent(); } }}>{L('Enviar reporte', 'Send report')}</button>
            <button type="button" className="btn-tactile" disabled={busy} onClick={async () => { const res = await call<{ path: string }>('report-save'); if (res) notify(`${L('Guardado en', 'Saved in')} ${res.path}`); }}>{L('Guardar en un archivo', 'Save to a file')}</button>
            <button type="button" className="btn-tactile" onClick={() => void openExternal(preview.github)}><ExternalLink size={15} /> {L('Abrir en GitHub', 'Open on GitHub')}</button>
          </div>
        </>
      )}
    </form>
  );
}

/** Sign in with a code on the community site. The password is never typed in the app. */
function LoginDialog({ onDone, onClose }: { onDone: () => void; onClose: () => void }) {
  const [login, setLogin] = useState<{ code: string; address: string; link: string; interval: number } | null>(null);
  const [error, setError] = useState('');
  const box = useRef<HTMLDivElement>(null);
  const finish = useRef(onDone);
  finish.current = onDone;
  const start = useCallback(async () => {
    setError(''); setLogin(null);
    const res = await community<{ code: string; address: string; link: string; interval: number }>('login');
    if (res.ok && res.data) setLogin(res.data); else setError(res.error ?? '');
  }, []);
  useEffect(() => { void start(); return () => { void community('cancel'); }; }, [start]);
  useEffect(() => {
    if (!login) return;
    focusFirst(box.current);
    let timer = 0;
    let alive = true;
    const wait = (seconds: number) => { timer = window.setTimeout(async () => {
      const res = await community<{ state: string; interval?: number }>('poll');
      if (!alive) return;
      if (!res.ok) { setError(res.error ?? ''); setLogin(null); } else if (res.data?.state === 'connected') finish.current(); else wait(res.data?.interval ?? seconds);
    }, seconds * 1000); };
    wait(login.interval);
    return () => { alive = false; window.clearTimeout(timer); };
  }, [login]);
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" role="dialog" aria-modal="true" aria-label={L('Iniciar sesión', 'Sign in')} ref={box} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head"><h2>{L('Iniciar sesión', 'Sign in')}</h2><button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button></div>
        {error ? <><div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{error}</span></div><button type="button" className="btn-tactile" data-first onClick={() => void start()}><RefreshCw size={15} /> {L('Reintentar', 'Try again')}</button></> : !login ? <p>{L('Conectando…', 'Connecting…')}</p> : (
          <>
            <p>{L('Abrir la página acá o en el celular, y entrar o crear la cuenta. Esta ventana se cierra sola.', 'Open the page here or on a phone, and sign in or create the account. This window closes by itself.')}</p>
            <button type="button" className="btn-tactile btn-play-glow btn-big" data-first onClick={() => void openExternal(login.link)}><ExternalLink size={17} /> {L('Abrir la página', 'Open the page')}</button>
            <dl className="sync-code"><div><dt>{L('Dirección', 'Address')}</dt><dd className="request-address">{login.address}</dd></div><div><dt>{L('Código', 'Code')}</dt><dd>{login.code}</dd></div></dl>
            <p className="tool-info" role="status"><RefreshCw size={14} className="spin" /> {L('Esperando…', 'Waiting…')}</p>
          </>
        )}
      </div>
    </div>
  );
}

export function RequestsSection({ overview, reload, library, start, startView, crash, notify }: {
  overview: CommunityOverview | null; reload: () => Promise<void>; library: GameItem[]; start?: GameItem | null; startView?: 'new' | 'report'; crash?: GameCrash; notify: Notify;
}) {
  const [view, setView] = useState<View>(startView ?? 'new');
  const [login, setLogin] = useState(false);
  const chosen = useRef(Boolean(startView));
  useEffect(() => { void reload(); }, [reload]);
  // The first time, show what is waiting: the inbox for the administrator, unread answers for everyone else.
  useEffect(() => {
    if (!overview || chosen.current) return;
    chosen.current = true;
    if (overview.account.admin) setView('inbox'); else if (overview.unread) setView('mine');
  }, [overview]);
  useEffect(() => {
    if (view !== 'mine' || !overview?.unread) return;
    void Promise.all(overview.mine.filter((r) => r.unread).map((r) => community('read', { id: r.id, updated: r.updated }))).then(() => fetchCommunity());
  }, [overview, view]);
  if (!overview) return <section className="page-enter"><p>{L('Cargando…', 'Loading…')}</p></section>;
  const views: Array<[View, React.ReactNode, string, number]> = [
    ...(overview.account.admin ? [['inbox', <Inbox size={16} />, L('Recibidas', 'Received'), overview.pending] as [View, React.ReactNode, string, number]] : []),
    ['new', <MessageSquarePlus size={16} />, L('Pedir un juego', 'Ask for a game'), 0],
    ['mine', <UserRound size={16} />, L('Mis solicitudes', 'My requests'), overview.unread],
    ['report', <Bug size={16} />, L('Avisar de un problema', 'Report a problem'), 0],
  ];
  return (
    <section className="page-enter requests-page" key="requests">
      <div className="toolbar-strip">
        <div className="segment-group" role="group" aria-label={L('Solicitudes', 'Requests')}>
          {views.map(([id, icon, label, count]) => (
            <button key={id} type="button" aria-pressed={view === id} className={`segment-btn ${view === id ? 'active' : ''}`} onClick={() => { sound.togglePop(true); setView(id); }}>{icon} {label}{count > 0 && <span className="nav-badge">{count}</span>}</button>
          ))}
        </div>
        <div className="toolbar-right">
          {overview.account.login ? (
            <><span className="toolbar-count">{overview.account.login}{overview.account.admin && ` · ${L('administrador', 'administrator')}`}</span>
              <button type="button" className="console-picker-btn" onClick={() => void reload()}><RefreshCw size={14} /> {L('Actualizar', 'Refresh')}</button>
              <button type="button" className="console-picker-btn" onClick={async () => { await community('logout'); setView('new'); await reload(); }}><LogOut size={14} /> {L('Cerrar sesión', 'Sign out')}</button></>
          ) : <button type="button" className="console-picker-btn" onClick={() => setLogin(true)}><UserRound size={14} /> {L('Iniciar sesión', 'Sign in')}</button>}
        </div>
      </div>
      {overview.error && <div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{overview.error}</span></div>}
      {view === 'new' ? <NewRequest overview={overview} start={start} onSent={() => void reload()} onLogin={() => setLogin(true)} />
        : view === 'mine' ? <MyRequests overview={overview} onNew={() => setView('new')} onLogin={() => setLogin(true)} />
        : view === 'inbox' ? <InboxView overview={overview} reload={reload} notify={notify} />
        : <ReportProblem library={library} start={start} crash={crash} onSent={() => void reload()} notify={notify} />}
      {login && <LoginDialog onClose={() => setLogin(false)} onDone={() => { setLogin(false); chosen.current = false; void reload(); notify(L('Sesión iniciada', 'Signed in')); }} />}
    </section>
  );
}
