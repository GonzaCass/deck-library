import { useCallback, useEffect, useRef, useState } from 'react';
import { ExternalLink, File, Folder, RefreshCw, TriangleAlert, X } from 'lucide-react';
import {
  type FormValue, type PortJob, type ToolAction, type ToolCard, type ToolField, type ToolForm, type ToolResult,
  artPathSrc, cancelPort, fetchTools, openExternal, openToolForm, runTool,
} from './api';
import { sound } from './audio';
import { NotesReader } from './Changelog';
import { focusFirst } from './focus';
import { L } from './i18n';
import { FilePicker } from './PortViews';

export type ToolScope = 'app' | 'game' | 'port' | 'ps5';
export type OpenTool = { id: string; target: string };

function initialValues(form: ToolForm): Record<string, FormValue> {
  return Object.fromEntries(form.fields.filter((f) => f.key).map((f) => [f.key as string, f.value ?? '']));
}

/** A picture kept by the app or published on the web. The initial stays until it arrives, or when there is none. */
function Picture({ icon, name }: { icon?: string | null; name: string }) {
  const [ready, setReady] = useState('');
  if (icon === undefined || icon === null) return null;
  const src = icon.startsWith('https://') ? icon : artPathSrc(icon);
  return <span className={`tool-icon ${src && ready === src ? 'ready' : ''}`} aria-hidden="true">{name.slice(0, 1).toUpperCase()}{src && <img src={src} alt="" loading="lazy" onLoad={() => setReady(src)} />}</span>;
}

/** One field of a tool. The backend describes it; this is the only place that knows how each kind looks. */
function Field({ field, value, set, pick, act, busy }: {
  field: ToolField; value: FormValue; set: (value: FormValue, refresh?: boolean) => void; pick: (field: ToolField, append?: boolean) => void; act: (action: ToolAction, extra?: Record<string, FormValue>) => void; busy: boolean;
}) {
  const id = `tool-${field.key ?? ''}`;
  const hint = field.hint ? <small id={`${id}-hint`}>{field.hint}</small> : null;
  const described = field.hint ? `${id}-hint` : undefined;
  switch (field.type) {
    case 'heading': return <h3 className="tool-heading">{field.text}</h3>;
    case 'info': return <p className={`tool-info ${field.tone ?? ''}`}>{field.text}</p>;
    case 'raw': return <div>{field.copy ? <div className="tool-raw-head"><strong className="tool-label">{field.label}</strong><CopyButton text={field.content ?? ''} /></div> : field.label && <strong className="tool-label">{field.label}</strong>}<pre className="tool-raw" tabIndex={0} data-scroll>{field.content}</pre></div>;
    case 'link': return (
      <div className="tool-link">
        <button type="button" className="btn-tactile" onClick={() => void openExternal(field.url ?? '')}><ExternalLink size={15} /> {field.label}</button>
        {field.text && <small>{field.text}</small>}
      </div>
    );
    case 'rows': return field.rows?.length ? (
      <ul className="tool-rows">
        {field.rows.map((row, i) => (
          <li key={`${row.title}-${i}`}>
            <Picture icon={row.icon} name={row.title} />
            <div className="tool-row-text">
              <strong>{row.ok === true ? '✓ ' : row.ok === false ? '✗ ' : ''}{row.title}</strong>
              {row.note && <span>{row.note}</span>}
              {row.detail && <small>{row.detail}</small>}
            </div>
            {row.actions.length > 0 && <div className="action-row">{row.actions.map((a) => <ActionButton key={a.id} action={a} act={act} busy={busy} />)}</div>}
          </li>
        ))}
      </ul>
    ) : <p className="tool-info">{field.text}</p>;
    case 'images': return field.images?.length ? (
      <div>
        <strong className="tool-label">{field.label}</strong>
        <div className="cover-picker-grid">
          {field.images.map((image) => (
            <button key={image.id} type="button" className="cover-candidate-card" disabled={busy} onClick={() => act({ id: 'use', label: field.label ?? '' }, { [field.key ?? 'image']: image.id })}>
              <img src={image.thumb} alt="" loading="lazy" /><span>{image.label}</span>
            </button>
          ))}
        </div>
      </div>
    ) : <p className="tool-info">{field.text}</p>;
    case 'hidden': return null;
    case 'switch': return (
      <div className="tool-switch">
        <span><strong>{field.label}</strong>{hint}</span>
        <button type="button" role="switch" aria-checked={Boolean(value)} aria-label={field.label} aria-describedby={described} className={`toggle-switch ${value ? 'on' : ''}`} onClick={() => { sound.togglePop(!value); set(!value); }}><span className="toggle-knob" /></button>
      </div>
    );
    case 'checks': {
      const chosen = new Set(Array.isArray(value) ? value : []);
      return (
        <fieldset className="tool-checks">
          <legend className="tool-label">{field.label} ({chosen.size})</legend>
          {field.options?.map((o) => (
            <label key={o.id}>
              <input type="checkbox" checked={chosen.has(o.id)} onChange={() => { if (chosen.has(o.id)) chosen.delete(o.id); else chosen.add(o.id); set([...chosen]); }} />
              {field.options?.some((other) => other.icon) && <Picture icon={o.icon} name={o.label} />}<span>{o.label}</span><small>{o.note}</small>
            </label>
          ))}
        </fieldset>
      );
    }
    case 'paths': {
      const list = Array.isArray(value) ? value : [];
      return (
        <div className="tool-field">
          <strong className="tool-label">{field.label}</strong>
          {list.map((path) => (
            <div key={path} className="tool-path"><code>{path}</code><button type="button" className="console-picker-btn" aria-label={`${L('Quitar', 'Remove')} ${path}`} onClick={() => set(list.filter((p) => p !== path))}><X size={14} /></button></div>
          ))}
          <button type="button" className="btn-tactile" onClick={() => pick(field, true)}><Folder size={15} /> {L('Agregar carpeta', 'Add a folder')}</button>
          {hint}
        </div>
      );
    }
    case 'file':
    case 'folder': return (
      <div className="tool-field">
        <strong className="tool-label">{field.label}</strong>
        <div className="tool-path">
          <code>{String(value) || L('Sin elegir', 'Not chosen')}</code>
          {Boolean(value) && <button type="button" className="console-picker-btn" aria-label={`${L('Quitar', 'Clear')} ${field.label}`} onClick={() => set('')}><X size={14} /></button>}
          <button type="button" className="btn-tactile" aria-label={`${L('Elegir', 'Choose')}: ${field.label}`} onClick={() => pick(field)}>{field.type === 'file' ? <File size={15} /> : <Folder size={15} />} {L('Elegir', 'Choose')}</button>
        </div>
        {hint}
      </div>
    );
    case 'pills': return (
      <div className="tool-field" role="group" aria-label={field.label}>
        <strong className="tool-label">{field.label}</strong>
        <div className="tool-pills">
          {field.options?.map((o) => <button key={o.id} type="button" className={`console-picker-btn ${value === o.id ? 'active' : ''}`} aria-pressed={value === o.id} disabled={busy} onClick={() => { sound.confirmChime(); set(o.id, field.refresh); }}>{o.icon && <Picture icon={o.icon} name={o.label} />}{o.label}</button>)}
        </div>
        {hint}
      </div>
    );
    case 'select': return (
      <div className="tool-field">
        <label className="tool-label" htmlFor={id}>{field.label}</label>
        <select id={id} className="tool-input" value={String(value)} aria-describedby={described} onChange={(e) => set(e.target.value, field.refresh)}>
          {field.options?.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        {hint}
      </div>
    );
    case 'area':
    case 'code': return (
      <div className="tool-field">
        <label className="tool-label" htmlFor={id}>{field.label}</label>
        <textarea id={id} className={`tool-input ${field.type}`} rows={field.type === 'code' ? 9 : 4} value={String(value)} aria-describedby={described} spellCheck={field.type === 'area'} onChange={(e) => set(e.target.value)} />
        {hint}
      </div>
    );
    default: return (
      <div className="tool-field">
        <label className="tool-label" htmlFor={id}>{field.label}</label>
        <input id={id} className="tool-input" type={field.type === 'secret' ? 'password' : field.type === 'number' ? 'number' : 'text'} min={field.min} max={field.max} step={field.step} value={String(value)} autoComplete="off" aria-describedby={described} onChange={(e) => set(e.target.value)} />
        {hint}
      </div>
    );
  }
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); } catch {
      // The window of the Deck may not offer the clipboard to pages.
      const area = document.createElement('textarea');
      area.value = text; document.body.appendChild(area); area.select(); document.execCommand('copy'); area.remove();
    }
    setCopied(true); window.setTimeout(() => setCopied(false), 1800);
  };
  return <button type="button" className="btn-tactile" onClick={() => void copy()}>{copied ? L('Copiado', 'Copied') : L('Copiar', 'Copy')}</button>;
}

function ActionButton({ action, act, busy, first }: { action: ToolAction; act: (action: ToolAction) => void; busy: boolean; first?: boolean }) {
  const tone = action.tone === 'play' ? 'btn-play-glow' : action.tone === 'danger' ? 'btn-danger' : '';
  return <button type="button" className={`btn-tactile ${tone}`} data-first={first ? '' : undefined} disabled={busy || action.disabled} onClick={() => act(action)}>{action.label}</button>;
}

/** A tool on top of the current page, or as part of it with `inline`: its fields, its actions and, when it takes a while, its progress. */
export function ToolDialog({ tool, jobs, inline = false, onClose, onResult, onJob }: {
  tool: OpenTool; inline?: boolean; jobs: Record<string, PortJob>; onClose: () => void; onResult: (result: ToolResult) => void; onJob: (job: PortJob) => void;
}) {
  const [form, setForm] = useState<ToolForm | null>(null);
  const [values, setValues] = useState<Record<string, FormValue>>({});
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<{ action: ToolAction; extra?: Record<string, FormValue> } | null>(null);
  const [picking, setPicking] = useState<{ field: ToolField; append: boolean } | null>(null);
  const [reading, setReading] = useState<{ title: string; text: string } | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const job = jobs[`tool:${tool.id}:${tool.target}`.toLowerCase()];
  const running = job?.status === 'running';
  const wasRunning = useRef(false);

  const load = useCallback(async (next?: Record<string, FormValue>, focus = false) => {
    const res = await openToolForm(tool.id, tool.target, next);
    if (!res.ok || !res.data) { setError(res.error || L('No se pudo abrir.', 'It could not be opened.')); return; }
    setForm(res.data);
    setValues({ ...next, ...initialValues(res.data) });
    if (focus) window.setTimeout(() => focusFirst(box.current?.querySelector('.tool-body') ?? null), 0);
  }, [tool.id, tool.target]);
  useEffect(() => { void load(undefined, !inline); }, [inline, load]);
  useEffect(() => {
    if (wasRunning.current && !running && job) {
      if (job.status === 'done') { setMessage(job.message); void load(); } else setError(job.message);
    }
    wasRunning.current = running;
  }, [job, load, running]);
  useEffect(() => { if (asking) focusFirst(box.current?.querySelector('.tool-ask') ?? null); }, [asking]);

  const run = async (action: ToolAction, extra?: Record<string, FormValue>) => {
    setAsking(null); setError(''); setMessage(''); setBusy(true);
    const all = { ...values, ...extra };
    const res = await runTool(tool.id, tool.target, action.id, all, Boolean(action.job));
    setBusy(false);
    if (!res.ok || !res.data) { sound.errorBuzz(); setError(res.error || L('No se pudo completar.', 'It could not be completed.')); return; }
    sound.confirmChime();
    if (res.data.notes) { setReading(res.data.notes); return; }
    if (res.data.job) {
      onJob(res.data.job);
      // A tool that starts the installation of a port hands over to that task.
      if (!res.data.job.repository.startsWith('tool:')) onClose();
      return;
    }
    onResult(res.data);
    if (res.data.close) { onClose(); return; }
    if (!inline) setMessage(res.data.message); // on a page, the notice of the app is enough
    // Show the new state, keeping what the person had typed or opened.
    await load({ ...all, ...res.data.values });
  };
  const act = (action: ToolAction, extra?: Record<string, FormValue>) => { if (action.confirm) setAsking({ action, extra }); else void run(action, extra); };
  const set = (field: ToolField, value: FormValue, refresh?: boolean) => {
    const next = { ...values, [field.key as string]: value };
    setValues(next);
    if (refresh) void load(next);
  };

  const content = (
    <>
        {form?.intro && <p className="tool-intro">{form.intro}</p>}
        <div className="tool-body">
          {form?.fields.map((field, i) => (
            <Field key={field.key ?? `${field.type}-${i}`} field={field} value={values[field.key ?? ''] ?? ''} busy={busy || running} act={act}
              set={(value, refresh) => set(field, value, refresh)} pick={(f, append = false) => setPicking({ field: f, append })} />
          ))}
        </div>
        {running && (
          <div className="port-job running" role="status"><RefreshCw size={16} className="spin" /><span>{job.message}</span>
            <button type="button" className="console-picker-btn" onClick={() => void cancelPort(job.repository)}>{L('Cancelar', 'Cancel')}</button></div>
        )}
        {error && <div className="port-job error" role="alert"><TriangleAlert size={16} /><span>{error}</span></div>}
        {message && !running && <div className="port-job" role="status"><span>{message}</span></div>}
        {asking ? (
          <div className="tool-ask" role="alertdialog" aria-label={asking.action.label}>
            <p>{asking.action.confirm}</p>
            <div className="action-row">
              <button type="button" className="btn-tactile" data-first onClick={() => setAsking(null)}>{L('Cancelar', 'Cancel')}</button>
              <button type="button" className={`btn-tactile ${asking.action.tone === 'danger' ? 'btn-danger' : 'btn-play-glow'}`} onClick={() => void run(asking.action, asking.extra)}>{asking.action.label}</button>
            </div>
          </div>
        ) : Boolean(form?.actions.length) && (
          <div className="action-row tool-actions">{form?.actions.map((a, i) => <ActionButton key={a.id} action={a} act={act} busy={busy || running} first={i === 0 && !form.fields.some((f) => f.key)} />)}</div>
        )}
    </>
  );
  const picker = picking && (
        <FilePicker extensions={picking.field.extensions ?? []} folder={picking.field.type !== 'file'} hidden title={picking.field.label} onClose={() => setPicking(null)}
          onPick={(path) => {
            const current = values[picking.field.key as string];
            set(picking.field, picking.append ? [...new Set([...(Array.isArray(current) ? current : []), path])] : path, picking.field.refresh);
            setPicking(null);
          }} />
  );
  const notes = reading && <NotesReader title={reading.title} text={reading.text} onClose={() => setReading(null)} />;
  if (inline) return <div className="tool-page" ref={box}>{content}{picker}{notes}</div>;
  return (
    <div className="modal-backdrop tool-backdrop" onClick={onClose}>
      <div className="modal-card tool-dialog" role="dialog" aria-modal="true" aria-label={form?.label ?? L('Herramienta', 'Tool')} ref={box} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{form?.label ?? L('Cargando…', 'Loading…')}</h2>
          <button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button>
        </div>
        {content}
      </div>
      {picker}{notes}
    </div>
  );
}

/** The tools of the app, of a game or of a port, grouped under their headings. */
export function ToolList({ scope, target = '', version = 0, onOpen }: { scope: ToolScope; target?: string; version?: number; onOpen: (tool: OpenTool) => void }) {
  const [tools, setTools] = useState<ToolCard[]>([]);
  useEffect(() => {
    let alive = true;
    void fetchTools(scope, target).then((res) => { if (alive && res) setTools(res.tools); });
    return () => { alive = false; };
  }, [scope, target, version]);
  const groups = [...new Set(tools.map((t) => t.group))];
  return (
    <div className="tool-groups">
      {groups.map((group) => (
        <section key={group} aria-label={group}>
          <h3>{group}</h3>
          <div className="tool-cards">
            {tools.filter((t) => t.group === group).map((t) => (
              <button key={t.id} type="button" className={t.tone} onClick={() => { sound.confirmChime(); onOpen({ id: t.id, target }); }}><strong>{t.label}</strong><small>{t.text}</small></button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
