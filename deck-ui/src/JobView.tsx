import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, Eye, Moon, Play, RefreshCw, Send, TriangleAlert, X } from 'lucide-react';
import { type PortJob, cancelPort, fetchJob, reportJob } from './api';
import { focusFirst } from './focus';
import { sound } from './audio';
import { L } from './i18n';
import { PortCoverThumb } from './parts';

const clockOf = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

function heading(job: PortJob): string {
  if (job.status === 'done') return L('Listo', 'Done');
  if (job.status === 'needs_files') return L('Falta un paso', 'One step left');
  if (job.status === 'cancelled') return L('Cancelado', 'Cancelled');
  if (job.status === 'error') return L('No se pudo terminar', 'It could not finish');
  if (job.kind === 'update') return L('Actualizando', 'Updating');
  if (job.kind === 'install') return L('Instalando', 'Installing');
  return L('Preparando', 'Preparing');
}

export function JobBar({ job }: { job: PortJob }) {
  const known = typeof job.percent === 'number';
  return (
    <div className={`job-bar ${known ? '' : 'unknown'}`} role="progressbar" aria-label={job.name} aria-valuemin={0} aria-valuemax={100} aria-valuenow={known ? job.percent! : undefined}>
      <span style={known ? { transform: `scaleX(${job.percent! / 100})` } : undefined} />
    </div>
  );
}

/** One long task: the game, how far it is, its log and, at the end, how it went. */
export function JobWindow({ job, cover, platform, onHide, onScreenOff, onPlay, onContinue, onRetry, onReported }: {
  job: PortJob; cover?: string; platform: string; onHide: () => void; onScreenOff: () => void; onPlay?: () => void; onContinue?: () => void;
  onRetry?: () => void; onReported: (id: string) => void;
}) {
  const [live, setLive] = useState<PortJob>(job);
  const [stopping, setStopping] = useState(false);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState('');
  const [preview, setPreview] = useState('');
  const box = useRef<HTMLDivElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const running = job.status === 'running';

  useEffect(() => {
    let alive = true;
    const read = async () => {
      const next = await fetchJob(job.repository);
      if (alive && next) setLive(next);
    };
    void read();
    if (!running) return () => { alive = false; };
    const id = window.setInterval(() => void read(), 700);
    return () => { alive = false; window.clearInterval(id); };
  }, [job.repository, running]);
  useEffect(() => { focusFirst(box.current); }, [running]);
  useEffect(() => { if (log.current && follow.current) log.current.scrollTop = log.current.scrollHeight; }, [live.log]);

  const shown = live.status === job.status ? live : job;
  const reported = job.reported || live.reported;
  const report = async (send: boolean) => {
    if (!send && preview) { setPreview(''); return; }
    setProblem('');
    setSending(send);
    const { data, error } = await reportJob(job.repository, send);
    setSending(false);
    if (!data) {
      sound.errorBuzz();
      setProblem(error || L('No se pudo enviar el reporte.', 'The report could not be sent.'));
    } else if (send) {
      sound.doneChime();
      onReported(data.id ?? '');
    } else {
      setPreview(data.content ?? '');
    }
  };
  const good = shown.status === 'done' || shown.status === 'needs_files';
  return (
    <div className="modal-backdrop job-backdrop">
      <div className="modal-card job-window" role="dialog" aria-modal="true" aria-label={`${heading(shown)}: ${job.name}`} ref={box}>
        <div className="job-hero">
          <PortCoverThumb title={job.name} platform={platform} src={cover} />
          <div className="job-info">
            <span className={`job-state ${shown.status}`}>
              {running ? <RefreshCw size={15} className="spin" /> : good ? <CheckCircle2 size={15} /> : <TriangleAlert size={15} />} {heading(shown)}
            </span>
            <h2>{job.name}</h2>
            <p role="status">{shown.message}</p>
            {shown.reason && <p className="job-reason">{shown.reason}</p>}
            {running && <JobBar job={shown} />}
            <small>{running ? L('Tiempo', 'Time') : L('Duró', 'It took')} {clockOf(shown.elapsed ?? 0)}{running && typeof shown.percent === 'number' && ` · ${shown.percent} %`}</small>
          </div>
        </div>
        <div className="job-log" ref={log} tabIndex={0} aria-label={L('Registro', 'Log')}
          onScroll={(e) => { const el = e.currentTarget; follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40; }}>
          {preview ? <pre>{preview}</pre> : (live.log ?? []).map(([at, text], i) => <div key={i}><time>{clockOf(at)}</time><span>{text}</span></div>)}
        </div>
        {shown.status === 'error' && !shown.no_report && (
          <p className="job-report" role="status">
            {problem || (reported
              ? `${L('Reporte enviado', 'Report sent')}: ${reported}.`
              : L('El reporte lleva el error, el registro y la versión del sistema. No incluye juegos ni contraseñas.', 'The report has the error, the log and the system version. It includes no games or passwords.'))}
          </p>
        )}
        <div className="action-row">
          {running ? (
            <>
              <button type="button" className="btn-tactile btn-accent-glow" data-first onClick={onScreenOff}><Moon size={16} /> {L('Apagar pantalla', 'Turn off screen')}</button>
              <button type="button" className="btn-tactile" data-close onClick={onHide}>{L('Seguir usando la app', 'Keep using the app')}</button>
              <button type="button" className="btn-tactile" disabled={stopping} onClick={() => { setStopping(true); void cancelPort(job.repository); }}>{stopping ? L('Cancelando…', 'Cancelling…') : L('Cancelar', 'Cancel')}</button>
            </>
          ) : (
            <>
              {onPlay && <button type="button" className="btn-tactile btn-play-glow" data-first onClick={onPlay}><Play size={16} fill="currentColor" /> {L('Jugar', 'Play')}</button>}
              {onContinue && <button type="button" className="btn-tactile btn-play-glow" data-first onClick={onContinue}>{L('Elegir el juego original', 'Choose the original game')}</button>}
              {shown.status === 'error' && !shown.no_report && !reported && (
                <>
                  <button type="button" className="btn-tactile btn-accent-glow" data-first disabled={sending} onClick={() => void report(true)}><Send size={16} /> {sending ? L('Enviando…', 'Sending…') : L('Reportar el error', 'Report the error')}</button>
                  <button type="button" className="btn-tactile" onClick={() => void report(false)}><Eye size={16} /> {preview ? L('Ver el registro', 'See the log') : L('Ver qué se envía', 'See what is sent')}</button>
                </>
              )}
              {onRetry && <button type="button" className="btn-tactile" onClick={onRetry}><RefreshCw size={16} /> {L('Reintentar', 'Try again')}</button>}
              <button type="button" className="btn-tactile" data-close onClick={onHide}><X size={16} /> {L('Cerrar', 'Close')}</button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/** Always in sight at the bottom: the task under way, or one that ended and nobody has seen. */
export function JobPill({ job, more, onOpen, onScreenOff }: { job: PortJob; more: number; onOpen: () => void; onScreenOff: () => void }) {
  const running = job.status === 'running';
  return (
    <div className={`job-pill ${job.status}`}>
      <button type="button" onClick={onOpen} aria-label={`${job.name}: ${job.message}`}>
        {running ? <RefreshCw size={14} className="spin" /> : job.status === 'error' ? <TriangleAlert size={14} /> : <CheckCircle2 size={14} />}
        <span>{job.name}</span>
        <small>{running ? (typeof job.percent === 'number' ? `${job.percent} %` : clockOf(job.elapsed ?? 0)) : heading(job)}{more > 0 && ` · +${more}`}</small>
      </button>
      {running && <button type="button" onClick={onScreenOff} aria-label={L('Apagar pantalla', 'Turn off screen')} title={L('Apagar pantalla', 'Turn off screen')}><Moon size={14} /></button>}
    </div>
  );
}

/** A fully black window: on an OLED panel those pixels are off. Any button brings the app back and does nothing else. */
export function ScreenOff({ onWake }: { onWake: () => void }) {
  const [hint, setHint] = useState(true);
  const box = useRef<HTMLDivElement>(null);
  const wake = useRef(onWake);
  wake.current = onWake;
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const entered = !document.fullscreenElement;
    box.current?.focus();
    if (entered) void document.documentElement.requestFullscreen?.().catch(() => {});
    const id = window.setTimeout(() => setHint(false), 2600);
    const stop = (e: Event) => { e.preventDefault(); e.stopImmediatePropagation(); wake.current(); };
    window.addEventListener('keydown', stop, true);
    return () => {
      window.clearTimeout(id);
      window.removeEventListener('keydown', stop, true);
      if (entered && document.fullscreenElement) void document.exitFullscreen().catch(() => {});
      before?.focus();
    };
  }, []);
  return (
    <div className="screen-off" role="dialog" aria-label={L('Pantalla apagada', 'Screen off')} tabIndex={-1} ref={box} onClick={onWake}>
      {hint && <span>{L('Cualquier botón vuelve a encender la pantalla. La tarea sigue.', 'Any button turns the screen back on. The task keeps going.')}</span>}
    </div>
  );
}
