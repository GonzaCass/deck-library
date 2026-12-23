import type { DeckAction } from './gamepad';

const REACHABLE = 'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), [tabindex="0"]';

/** The open dialog on top, or the whole window. Focus never leaves a dialog. */
function scope(): HTMLElement {
  const dialogs = document.querySelectorAll<HTMLElement>('[role="dialog"]');
  return dialogs[dialogs.length - 1] ?? document.body;
}

function reachable(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(REACHABLE)).filter((el) => {
    const box = el.getBoundingClientRect();
    return box.width > 0 && box.height > 0;
  });
}

export function focusFirst(root: ParentNode | null = scope().querySelector('main') ?? scope()) {
  const first = root?.querySelector<HTMLElement>(`[data-first]:not([disabled])`) ?? root?.querySelector<HTMLElement>(REACHABLE);
  first?.focus();
  return Boolean(first);
}

/** Move the focus to the nearest control in a direction. Returns false when there is none. */
export function moveFocus(dir: Extract<DeckAction, 'left' | 'right' | 'up' | 'down'>): boolean {
  document.documentElement.dataset.nav = 'keys';
  const root = scope();
  const active = document.activeElement as HTMLElement | null;
  if (!active || active === document.body || !root.contains(active)) return focusFirst(root.querySelector('main') ?? root);
  const from = active.getBoundingClientRect();
  const across = dir === 'left' || dir === 'right';
  const forward = dir === 'right' || dir === 'down';
  let best: HTMLElement | null = null;
  let bestScore = Infinity;
  for (const el of reachable(root)) {
    if (el === active || el.contains(active) || active.contains(el)) continue;
    const to = el.getBoundingClientRect();
    const gap = across ? (forward ? to.left - from.right : from.left - to.right) : forward ? to.top - from.bottom : from.top - to.bottom;
    if (gap < -4) continue;
    // Controls on the same row or column win over nearer ones to the side.
    const overlap = across ? Math.min(to.bottom, from.bottom) - Math.max(to.top, from.top) : Math.min(to.right, from.right) - Math.max(to.left, from.left);
    const centre = across ? Math.abs((to.top + to.bottom) / 2 - (from.top + from.bottom) / 2) : Math.abs((to.left + to.right) / 2 - (from.left + from.right) / 2);
    const score = Math.max(0, gap) + (overlap > 0 ? centre * 0.2 : 400 + centre * 2);
    if (score < bestScore) { bestScore = score; best = el; }
  }
  if (!best) return false;
  best.focus({ preventScroll: true });
  best.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  return true;
}

window.addEventListener('pointerdown', () => { delete document.documentElement.dataset.nav; });
