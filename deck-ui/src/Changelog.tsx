import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Maximize2, X } from 'lucide-react';
import { sound } from './audio';
import { L } from './i18n';

/** The notes of a version in a dialog of their own, larger. The stick or the D-pad moves the text, and B closes it. */
export function NotesReader({ title, text, onClose }: { title: string; text: string; onClose: () => void }) {
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    box.current?.focus({ preventScroll: true });
    return () => { window.setTimeout(() => { if (before?.isConnected) before.focus({ preventScroll: true }); }, 0); };
  }, []);
  return createPortal(
    <div className="modal-backdrop notes-backdrop" onClick={(e) => { e.stopPropagation(); onClose(); }}>
      <div className="modal-card notes-reader" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="console-picker-btn" data-close onClick={onClose}><X size={14} /> {L('Cerrar', 'Close')}</button>
        </div>
        <pre className="modal-changelog" tabIndex={0} data-scroll data-first ref={box}>{text}</pre>
      </div>
    </div>,
    document.querySelector('[data-theme]') ?? document.body
  );
}

/** The notes of a version inside a page. Selected, the stick moves the text; A or X opens it larger. */
export function Changelog({ title, text, empty }: { title: string; text: string; empty: string }) {
  const [open, setOpen] = useState(false);
  if (!text) return <p className="modal-changelog">{empty}</p>;
  const enlarge = () => { sound.confirmChime(); setOpen(true); };
  return (
    <>
      <div className="notes-box">
        <pre className="modal-changelog" tabIndex={0} data-scroll data-opens aria-label={`${title}. ${L('Abrir en grande', 'Open larger')}`} onClick={() => { if (!window.getSelection()?.toString()) enlarge(); }}>{text}</pre>
        <small className="notes-hint"><Maximize2 size={13} aria-hidden="true" /> {L('Stick para desplazar, A para leer en grande', 'Stick to scroll, A to read it larger')}</small>
      </div>
      {open && <NotesReader title={title} text={text} onClose={() => setOpen(false)} />}
    </>
  );
}
