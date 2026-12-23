import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, FolderOpen, Gamepad2, Play, Star, TriangleAlert } from 'lucide-react';
import { type GameItem, type LocateInfo, coverSrc, fetchLocateInfo, locateGame } from './api';
import { sound } from './audio';
import { ConsoleIcon, CoverConsoleBadge, platformAccent } from './ConsoleBadge';
import { L } from './i18n';

export function monogram(title: string): string {
  const words = title.replace(/[^A-Za-z0-9 ]/g, '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return 'DL';
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

/** Average colour of the top and bottom rows of an image, so a square cover's letterbox looks like part of the cover. */
function edgeColour(img: HTMLImageElement): string | null {
  try {
    const canvas = document.createElement('canvas');
    canvas.width = 32;
    canvas.height = 32;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, 32, 32);
    const rows = [...ctx.getImageData(2, 1, 28, 2).data, ...ctx.getImageData(2, 29, 28, 2).data]; // a little inside: many covers have a thin black border
    let r = 0, g = 0, b = 0, n = 0;
    for (let i = 0; i < rows.length; i += 4) { r += rows[i]; g += rows[i + 1]; b += rows[i + 2]; n += 1; }
    if (!n) return null;
    // Toned down toward the interface background, so mixed edges never give a muddy band.
    const mix = (value: number, base: number) => Math.round((value / n) * 0.42 + base * 0.58);
    return `rgb(${mix(r, 11)}, ${mix(g, 15)}, ${mix(b, 27)})`;
  } catch {
    return null; // an image without CORS cannot be read: keep the neutral frame colour
  }
}

/** The cover's colours behind the page. It is reduced once to a few pixels and stretched, which costs nothing per frame; a live blur did. */
export const AmbientCover = React.memo(function AmbientCover({ src }: { src?: string }) {
  const canvas = React.useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (!src) { setReady(false); return; }
    let alive = true;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const target = canvas.current;
      const small = document.createElement('canvas');
      small.width = 8; small.height = 5;
      const reduce = small.getContext('2d');
      const draw = target?.getContext('2d');
      if (!alive || !target || !reduce || !draw) return;
      const height = Math.min(img.naturalHeight, img.naturalWidth * 0.63);
      reduce.drawImage(img, 0, (img.naturalHeight - height) / 3, img.naturalWidth, height, 0, 0, 8, 5);
      draw.imageSmoothingQuality = 'high';
      draw.drawImage(small, 0.5, 0.5, 7, 4, 0, 0, target.width, target.height);
      setReady(true);
    };
    img.onerror = () => { if (alive) setReady(false); };
    img.src = src;
    return () => { alive = false; };
  }, [src]);
  return <canvas ref={canvas} width={96} height={60} className={`ambient-cover ${ready ? 'on' : ''}`} aria-hidden="true" />;
});

export const CoverGraphic = React.memo(function CoverGraphic({
  game,
  showPlayPill = false,
  onQuickPlay,
}: {
  game: GameItem;
  showPlayPill?: boolean;
  onQuickPlay?: (game: GameItem) => void;
}) {
  const [failed, setFailed] = useState(false);
  const [isPortrait, setIsPortrait] = useState(true);
  const [fill, setFill] = useState<string | null>(null);
  const src = coverSrc(game, showPlayPill ? 'small' : 'full');
  const accent = platformAccent(game.platform, game.accent);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  return (
    <div className="cover-frame" style={{ ['--card-accent' as string]: accent, ...(fill && !isPortrait ? { background: fill } : {}) }}>
      <CoverConsoleBadge platform={game.platform} />
      {game.favorite && (
        <span className="cover-fav-star" aria-label={L('Favorito', 'Favorite')}>
          <Star size={13} fill="currentColor" />
        </span>
      )}
      {src && !failed ? (
        <>
          <img
            className={`cover-img ${isPortrait ? 'portrait' : ''}`}
            src={src}
            crossOrigin="anonymous"
            alt={game.name}
            loading="lazy"
            decoding="async"
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth && img.naturalHeight) {
                const ratio = img.naturalWidth / img.naturalHeight;
                const portrait = ratio >= 0.54 && ratio <= 0.82;
                setIsPortrait(portrait);
                setFill(portrait ? null : edgeColour(img));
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
      {game.missing_label && (
        <span className="cover-missing-badge" title={game.missing_reason || game.missing_label}>
          <TriangleAlert size={11} /> {game.missing_label}
        </span>
      )}
      {showPlayPill && (
        <span
          className="cover-play-pill"
          role="button"
          tabIndex={-1}
          onClick={(e) => {
            if (onQuickPlay) {
              e.stopPropagation();
              onQuickPlay(game);
            }
          }}
        >
          <Play size={12} fill="currentColor" /> {L('Jugar', 'Play')}
        </span>
      )}
    </div>
  );
});

export const PortCoverThumb = React.memo(function PortCoverThumb({
  title,
  platform,
  src,
}: {
  title: string;
  platform: string;
  src?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [isPortrait, setIsPortrait] = useState(true);
  const [fill, setFill] = useState<string | null>(null);
  const accent = platformAccent(platform);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  return (
    <div className="port-cover-thumb" style={{ ['--card-accent' as string]: accent, ...(fill && !isPortrait ? { background: fill } : {}) }}>
      <CoverConsoleBadge platform={platform} />
      {src && !failed ? (
        <>
          <img
            className={`cover-img ${isPortrait ? 'portrait' : ''}`}
            src={src}
            crossOrigin="anonymous"
            alt={title}
            loading="lazy"
            decoding="async"
            onLoad={(e) => {
              const img = e.currentTarget;
              if (img.naturalWidth && img.naturalHeight) {
                const ratio = img.naturalWidth / img.naturalHeight;
                const portrait = ratio >= 0.54 && ratio <= 0.84;
                setIsPortrait(portrait);
                setFill(portrait ? null : edgeColour(img));
              }
            }}
            onError={() => setFailed(true)}
          />
        </>
      ) : (
        <div className="cover-art-fallback">
          <span className="cover-monogram" style={{ fontSize: '1.85rem' }}>{monogram(title)}</span>
        </div>
      )}
    </div>
  );
});

/** A port whose files moved (another folder, the microSD): offer the likely folders and a typed path. */
export function LocatePanel({ game, onLocated, notify }: { game: GameItem; onLocated: (library: GameItem[]) => void; notify: (msg: string) => void }) {
  const [info, setInfo] = useState<LocateInfo | null>(null);
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    setInfo(null); setError(''); setPath('');
    void fetchLocateInfo(game.id).then((value) => { if (alive) setInfo(value); });
    return () => { alive = false; };
  }, [game.id]);
  if (!info?.supported) return null;
  const use = async (folder: string) => {
    setBusy(true); setError('');
    const res = await locateGame(game.id, folder);
    setBusy(false);
    if (res.ok && res.data) { onLocated(res.data.library); notify(L('Carpeta del port actualizada', 'Port folder updated')); }
    else setError(res.error || L('No se pudo usar esa carpeta.', 'That folder could not be used.'));
  };
  return (
    <div className="locate-panel" aria-label={L('Ubicar el port', 'Locate the port')}>
      <strong>{L('Ubicar el port', 'Locate the port')}</strong>
      <span className="locate-hint">{L('Si se movió a otra carpeta o a la microSD, elegir su ubicación actual.', 'If it moved to another folder or to the microSD, choose where it is now.')}</span>
      {info.candidates.map((folder) => (
        <button key={folder} type="button" className="btn-tactile" disabled={busy} onClick={() => void use(folder)}>
          <FolderOpen size={15} /> {L('Usar', 'Use')} {folder}
        </button>
      ))}
      <div className="locate-row">
        <input className="locate-input" value={path} placeholder="/home/deck/ports/…" onChange={(e) => setPath(e.target.value)} aria-label={L('Carpeta del port', 'Port folder')} />
        <button type="button" className="btn-tactile" disabled={busy || !path.trim()} onClick={() => void use(path)}>{L('Usar esta carpeta', 'Use this folder')}</button>
      </div>
      {error && <span className="locate-error" role="alert">{error}</span>}
    </div>
  );
}

export function ConsolePicker({
  value,
  options,
  allLabel,
  onChange,
}: {
  value: string;
  options: Array<{ name: string; count?: number }>;
  allLabel: string;
  onChange: (next: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener('mousedown', onDocClick);
    return () => window.removeEventListener('mousedown', onDocClick);
  }, [open]);

  const isAll = value === 'All';

  return (
    <div className="console-picker" ref={ref}>
      <button
        type="button"
        className={`console-picker-btn ${!isAll ? 'active' : ''}`}
        style={{ ['--picker-accent' as string]: isAll ? '#22d3ee' : platformAccent(value) }}
        onClick={() => {
          sound.navTick();
          setOpen((v) => !v);
        }}
        aria-expanded={open}
      >
        {!isAll && <ConsoleIcon platform={value} size={15} />}
        <span>{isAll ? allLabel : value}</span>
        <ChevronDown size={14} style={{ opacity: 0.72, transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 160ms ease' }} />
      </button>

      {open && (
        <div className="console-picker-menu" role="listbox">
          <button
            type="button"
            className={`console-picker-item ${isAll ? 'selected' : ''}`}
            onClick={() => {
              sound.togglePop(true);
              onChange('All');
              setOpen(false);
            }}
          >
            <span className="console-picker-item-left">
              <Gamepad2 size={15} />
              <span>{allLabel}</span>
            </span>
          </button>
          {options.map((opt) => (
            <button
              key={opt.name}
              type="button"
              className={`console-picker-item ${value === opt.name ? 'selected' : ''}`}
              style={{ ['--picker-accent' as string]: platformAccent(opt.name) }}
              onClick={() => {
                sound.togglePop(true);
                onChange(opt.name);
                setOpen(false);
              }}
            >
              <span className="console-picker-item-left">
                <span className="console-picker-icon" style={{ color: platformAccent(opt.name) }}>
                  <ConsoleIcon platform={opt.name} size={15} />
                </span>
                <span>{opt.name}</span>
              </span>
              {typeof opt.count === 'number' && <span className="console-picker-count">{opt.count}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

