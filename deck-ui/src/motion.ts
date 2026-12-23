import { flushSync } from 'react-dom';

/**
 * Movement of the interface: the frame that slides from one control to the next, lists that glide
 * instead of jumping, and the change from one page to another. All of it stops with "Animations" off.
 */
export type Entrance = 'next' | 'prev' | 'in' | 'out';

export const animated = () => document.querySelector<HTMLElement>('.deck-shell')?.dataset.animations !== 'false';
/** How much of the remaining way is covered in this frame, whatever the refresh rate. */
const step = (ms: number, settle: number) => 1 - Math.exp(-ms / settle);

/* ---------- Lists ---------- */
type Glide = { left: number; top: number };
const glides = new Map<HTMLElement, Glide>();
let glideFrame = 0;
let glideAt = 0;

function runGlides(now: number) {
  const part = step(Math.min(50, now - glideAt), 65);
  glideAt = now;
  for (const [box, to] of glides) {
    const dy = to.top - box.scrollTop;
    const dx = to.left - box.scrollLeft;
    if (!box.isConnected || (Math.abs(dy) < 1.5 && Math.abs(dx) < 1.5)) {
      if (box.isConnected) { box.scrollTop = to.top; box.scrollLeft = to.left; }
      glides.delete(box);
      continue;
    }
    // Scroll positions may be rounded, so every frame moves one pixel at least.
    if (Math.abs(dy) >= 1.5) box.scrollTop += Math.sign(dy) * Math.max(1, Math.abs(dy) * part);
    if (Math.abs(dx) >= 1.5) box.scrollLeft += Math.sign(dx) * Math.max(1, Math.abs(dx) * part);
  }
  glideFrame = glides.size ? requestAnimationFrame(runGlides) : 0;
}

export function stopGlides() { glides.clear(); }

/** Bring a control into view with room around it, so the next one is already visible. */
export function glideTo(el: HTMLElement) {
  for (let box = el.parentElement; box && box !== document.body; box = box.parentElement) {
    const style = getComputedStyle(box);
    const tall = /auto|scroll/.test(style.overflowY) && box.scrollHeight > box.clientHeight + 1;
    const wide = /auto|scroll/.test(style.overflowX) && box.scrollWidth > box.clientWidth + 1;
    if (!tall && !wide) continue;
    const view = box.getBoundingClientRect();
    const at = el.getBoundingClientRect();
    const going = glides.get(box);
    const place = (start: number, size: number, from: number, room: number, now: number, max: number, heading?: number) => {
      const pad = Math.max(0, Math.min(90, (room - size) / 2));
      const begin = start - from + now;
      let to = heading ?? now;
      if (begin - pad < to) to = begin - pad;
      else if (begin + size + pad > to + room) to = begin + size + pad - room;
      return Math.round(Math.max(0, Math.min(max, to)));
    };
    const top = tall ? place(at.top, at.height, view.top, box.clientHeight, box.scrollTop, box.scrollHeight - box.clientHeight, going?.top) : box.scrollTop;
    const left = wide ? place(at.left, at.width, view.left, box.clientWidth, box.scrollLeft, box.scrollWidth - box.clientWidth, going?.left) : box.scrollLeft;
    if (!animated()) { box.scrollTop = top; box.scrollLeft = left; continue; }
    glides.set(box, { left, top });
    if (!glideFrame) { glideAt = performance.now(); glideFrame = requestAnimationFrame(runGlides); }
  }
}

/* ---------- Selection frame ---------- */
let ring: HTMLElement | null = null;
let marked: HTMLElement | null = null;
let ringFrame = 0;
let ringAt = 0;
let shape = { x: 0, y: 0, w: 0, h: 0 };
let onLost: () => void = () => {};
export function whenFocusIsLost(callback: () => void) { onLost = callback; }

/** The part of a control that the frame surrounds. */
const framed = (el: HTMLElement) => el.querySelector<HTMLElement>(':scope > .cover-frame') ?? el.closest<HTMLElement>('.search-pill') ?? el;

function runRing(now: number) {
  ringFrame = 0;
  const root = document.documentElement;
  if (root.dataset.nav !== 'keys') { unmark(); ring?.classList.remove('on'); return; }
  let el = document.activeElement as HTMLElement | null;
  if (!el || el === document.body || !el.isConnected || (el as HTMLButtonElement).disabled) {
    onLost();
    el = document.activeElement as HTMLElement | null;
  }
  const hidden = !el || el === document.body || el.classList.contains('screen-off');
  if (hidden) { unmark(); ring?.classList.remove('on'); }
  else {
    const target = framed(el!);
    const box = target.getBoundingClientRect();
    const gap = 4;
    const to = { x: box.left - gap, y: box.top - gap, w: box.width + gap * 2, h: box.height + gap * 2 };
    if (!ring) { ring = document.createElement('div'); ring.className = 'focus-ring'; ring.setAttribute('aria-hidden', 'true'); document.body.append(ring); }
    if (marked !== el) {
      unmark();
      marked = el;
      el!.dataset.focused = '';
      ring.style.borderRadius = `${(parseFloat(getComputedStyle(target).borderTopLeftRadius) || 8) + gap}px`;
    }
    const shown = ring.classList.contains('on');
    const part = shown && animated() ? step(Math.min(50, now - ringAt), 42) : 1;
    let moved = !shown;
    for (const key of ['x', 'y', 'w', 'h'] as const) {
      const left = to[key] - shape[key];
      const next = Math.abs(left) < 0.4 ? to[key] : shape[key] + left * part;
      if (next !== shape[key]) { shape[key] = next; moved = true; }
    }
    if (moved) {
      ring.style.transform = `translate3d(${shape.x}px, ${shape.y}px, 0)`;
      ring.style.width = `${shape.w}px`;
      ring.style.height = `${shape.h}px`;
    }
    ring.classList.add('on');
  }
  ringAt = now;
  ringFrame = requestAnimationFrame(runRing);
}

function unmark() {
  if (marked) delete marked.dataset.focused;
  marked = null;
}

/** The controller is in use: show what is selected. Works even when the window does not have the system's focus. */
export function showRing() {
  document.documentElement.dataset.nav = 'keys';
  if (!ringFrame) { ringAt = performance.now(); ringFrame = requestAnimationFrame(runRing); }
}

window.addEventListener('pointerdown', () => { delete document.documentElement.dataset.nav; stopGlides(); });
window.addEventListener('wheel', stopGlides, { passive: true });

/* ---------- Pages and dialogs ---------- */
let leaving = 0;
/** Fade the current page out, change it, and let the new one come in from where the player is heading. */
export function changePage(entrance: Entrance, apply: () => void, after: () => void = () => {}) {
  // The new page must be in place when this returns, so it can be scrolled and selected at once.
  const change = () => { flushSync(apply); after(); };
  const main = document.querySelector<HTMLElement>('.main-viewport');
  const page = main?.firstElementChild as HTMLElement | null | undefined;
  window.clearTimeout(leaving);
  if (main) main.dataset.enter = entrance;
  if (!main || !page || !animated()) { change(); return; }
  const to = { next: 'translate3d(-18px,0,0)', prev: 'translate3d(18px,0,0)', in: 'scale(1.015)', out: 'scale(0.985)' }[entrance];
  const out = page.animate([{}, { opacity: 0, transform: to }], { duration: 90, easing: 'ease-in', fill: 'forwards' });
  leaving = window.setTimeout(() => {
    change();
    // The same page may stay (it was already open): never leave it faded.
    requestAnimationFrame(() => requestAnimationFrame(() => out.cancel()));
  }, 90);
}

/** A dialog that closes fades away: a lifeless copy of it does, because React has already removed the real one. */
export function fadeClosedDialogs(shell: HTMLElement) {
  const watch = new MutationObserver((changes) => {
    if (!animated()) return;
    for (const change of changes) for (const node of change.removedNodes) {
      if (!(node instanceof HTMLElement) || !node.classList.contains('modal-backdrop') || node.dataset.ghost) continue;
      const ghost = node.cloneNode(true) as HTMLElement;
      ghost.dataset.ghost = 'true';
      ghost.inert = true;
      ghost.setAttribute('aria-hidden', 'true');
      ghost.querySelectorAll('[role="dialog"], [data-focused]').forEach((el) => { el.removeAttribute('role'); el.removeAttribute('data-focused'); });
      shell.append(ghost);
      ghost.querySelector('.modal-card')?.animate([{ transform: 'none' }, { transform: 'translate3d(0,10px,0) scale(0.98)' }], { duration: 150, easing: 'ease-in', fill: 'forwards' });
      const end = ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 150, easing: 'ease-in', fill: 'forwards' });
      end.onfinish = end.oncancel = () => ghost.remove();
    }
  });
  watch.observe(shell, { childList: true, subtree: true });
  return () => watch.disconnect();
}

/** Slide the mark of the current section to its place in the menu. */
export function placeGlider(glider: HTMLElement | null, first: boolean) {
  const item = glider?.parentElement?.querySelector<HTMLElement>('[aria-current="page"]');
  if (!glider || !item) return;
  if (first) glider.style.transition = 'none';
  glider.style.transform = `translate3d(0, ${item.offsetTop}px, 0)`;
  glider.style.height = `${item.offsetHeight}px`;
  if (first) { void glider.offsetHeight; glider.style.transition = ''; }
}

