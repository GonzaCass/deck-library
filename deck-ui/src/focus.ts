import type { DeckAction } from './gamepad';
import { glideTo, showRing, whenFocusIsLost } from './motion';

const REACHABLE = 'button:not([disabled]), summary, a[href], input:not([disabled]), select:not([disabled]), [tabindex="0"]';

/** What was selected before, newest last: closing a dialog returns there. */
const visited: HTMLElement[] = [];
function select(el: HTMLElement) {
  el.focus({ preventScroll: true });
  if (visited[visited.length - 1] !== el) visited.push(el);
  if (visited.length > 12) visited.shift();
  glideTo(el);
}

const usable = (el: HTMLElement | null | undefined): el is HTMLElement => Boolean(el?.isConnected && !(el as HTMLButtonElement).disabled && el.getBoundingClientRect().width);
whenFocusIsLost(() => {
  const root = scope();
  for (let i = visited.length - 1; i >= 0; i -= 1) {
    const el = [visited[i], visited[i].closest<HTMLElement>('[data-card]')].find((x) => usable(x) && root.contains(x));
    if (el) { visited.length = i + 1; el.focus({ preventScroll: true }); return; }
  }
});
window.addEventListener('focusin', (e) => {
  const el = e.target as HTMLElement;
  if (el !== document.body && visited[visited.length - 1] !== el) visited.push(el);
  if (visited.length > 12) visited.shift();
});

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
  if (first) select(first);
  return Boolean(first);
}

/** After changing section with the controller, select its first card as soon as there is one. */
let waiting = 0;
export function focusContent(game = '') {
  window.clearInterval(waiting);
  const before = document.activeElement;
  let tries = 0;
  const look = () => {
    tries += 1;
    if (document.querySelector('[role="dialog"]') || (tries > 1 && document.activeElement !== before && document.activeElement !== document.body)) { window.clearInterval(waiting); return; }
    const main = document.querySelector<HTMLElement>('main');
    const card = (game && main?.querySelector<HTMLElement>(`[data-game="${CSS.escape(game)}"]`)) || main?.querySelector<HTMLElement>('[data-first]:not([disabled]), .game-card, [data-card], .port-card-button');
    if (card) { select(card); window.clearInterval(waiting); }
    else if (tries > 10) { window.clearInterval(waiting); focusFirst(main); }
  };
  waiting = window.setInterval(look, 80);
  look();
}

/** Up and down move the text of a selected box of notes. Returns false at its ends, where the focus goes on. */
export function scrollText(dir: DeckAction): boolean {
  const box = document.activeElement?.closest<HTMLElement>('[data-scroll]');
  if (!box || (dir !== 'up' && dir !== 'down')) return false;
  const before = box.scrollTop;
  box.scrollTop += dir === 'down' ? 72 : -72;
  return Math.abs(box.scrollTop - before) >= 1;
}

/** The right stick moves the selected text, or what is under the open dialog or page. `amount` is in pixels. */
export function scrollFree(amount: number) {
  const root = scope();
  const active = document.activeElement?.closest<HTMLElement>('[data-scroll]');
  const box = (active && root.contains(active) ? active : null)
    ?? Array.from(root.querySelectorAll<HTMLElement>('[data-scroll]')).find((el) => el.scrollHeight > el.clientHeight + 1)
    ?? (root === document.body ? document.querySelector<HTMLElement>('.main-viewport') : root);
  if (box) box.scrollTop += amount;
}

/** Move the focus to the nearest control in a direction. Returns false when there is none. */
export function moveFocus(dir: Extract<DeckAction, 'left' | 'right' | 'up' | 'down'>): boolean {
  showRing();
  window.clearInterval(waiting);
  const root = scope();
  const active = document.activeElement as HTMLElement | null;
  if (!active || active === document.body || !root.contains(active)) return focusFirst(root.querySelector('main') ?? root);
  // A card with buttons is one stop: right goes into its buttons, left comes back to the card.
  const card = active.closest<HTMLElement>('[data-card]');
  if (card) {
    const stops = [card, ...reachable(card)];
    const at = stops.indexOf(active);
    const next = dir === 'right' ? stops[at + 1] : dir === 'left' && at > 0 ? stops[at - 1] : undefined;
    if (next) { select(next); return true; }
  }
  const from = (card ?? active).getBoundingClientRect();
  const across = dir === 'left' || dir === 'right';
  const forward = dir === 'right' || dir === 'down';
  let best: HTMLElement | null = null;
  let bestScore = Infinity;
  // Up and down stay in the menu or in the page; only left and right go from one to the other.
  const menu = active.closest('aside');
  for (const el of reachable(root)) {
    if (!across && el.closest('aside') !== menu) continue;
    if (el === active || el.contains(active) || active.contains(el)) continue;
    const inside = el.closest('[data-card]');
    if (inside && inside !== el) continue;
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
  if (!menu && best.closest('aside')) best = best.closest('aside')!.querySelector<HTMLElement>('[aria-current="page"]') ?? best;
  select(best);
  return true;
}
