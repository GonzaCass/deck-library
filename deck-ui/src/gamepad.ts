/**
 * Steam Deck / Gamepad API + Keyboard controller hook.
 * Supports D-pad, Left Stick, Right Stick to scroll, A/B/X/Y, and LB/RB tab switching at 60Hz with crisp repeat timing.
 */
import { useEffect, useRef } from 'react';
import { scrollFree } from './focus';

export type DeckAction =
  | 'left'
  | 'right'
  | 'up'
  | 'down'
  | 'confirm'
  | 'back'
  | 'search'
  | 'options'
  | 'tabPrev'
  | 'tabNext'
  | 'toggleSidebar';

export function useDeckControls(onAction: (action: DeckAction) => void) {
  const cbRef = useRef(onAction);
  cbRef.current = onAction;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA');
      if (typing) {
        if (e.key === 'Escape') {
          target.blur();
          cbRef.current('back');
        }
        return;
      }
      switch (e.key) {
        case 'ArrowLeft':
          e.preventDefault();
          cbRef.current('left');
          break;
        case 'ArrowRight':
          e.preventDefault();
          cbRef.current('right');
          break;
        case 'ArrowUp':
          e.preventDefault();
          cbRef.current('up');
          break;
        case 'ArrowDown':
          e.preventDefault();
          cbRef.current('down');
          break;
        case 'Enter':
        case ' ':
          e.preventDefault();
          cbRef.current('confirm');
          break;
        case 'Escape':
        case 'Backspace':
          e.preventDefault();
          cbRef.current('back');
          break;
        case '/':
        case 'x':
        case 'X':
          e.preventDefault();
          cbRef.current('search');
          break;
        case 'y':
        case 'Y':
          e.preventDefault();
          cbRef.current('options');
          break;
        case 'q':
        case 'Q':
        case '[':
        case 'PageUp':
          e.preventDefault();
          cbRef.current('tabPrev');
          break;
        case 'e':
        case 'E':
        case ']':
        case 'PageDown':
          e.preventDefault();
          cbRef.current('tabNext');
          break;
        case 'F2':
          e.preventDefault();
          cbRef.current('toggleSidebar');
          break;
      }
    };
    window.addEventListener('keydown', onKey);

    let raf = 0;
    const prevButtons: Record<number, boolean> = {};
    /** A held direction moves once, waits a moment and then runs. */
    let held: DeckAction | null = null;
    let nextDirAt = 0;

    let last = 0;
    const poll = (ts: number) => {
      const passed = Math.min(50, ts - last);
      last = ts;
      const pads = navigator.getGamepads ? navigator.getGamepads() : [];
      const pad = pads.find((p): p is Gamepad => Boolean(p && p.connected));
      if (pad) {
        const edge = (idx: number, action: DeckAction) => {
          const pressed = Boolean(pad.buttons[idx]?.pressed);
          if (pressed && !prevButtons[idx]) cbRef.current(action);
          prevButtons[idx] = pressed;
        };
        edge(0, 'confirm');  // A
        edge(1, 'back');     // B
        edge(2, 'search');   // X
        edge(3, 'options');  // Y
        edge(4, 'tabPrev');       // L1 / LB
        edge(5, 'tabNext');       // R1 / RB
        edge(8, 'toggleSidebar'); // View / Select (toggle left sidebar)

        const free = pad.axes[3] ?? 0;
        if (Math.abs(free) > 0.2) scrollFree(Math.trunc(free * Math.abs(free) * passed * 1.4) || Math.sign(free));

        const ax = pad.axes[0] ?? 0;
        const ay = pad.axes[1] ?? 0;
        const dir: DeckAction | null =
          pad.buttons[14]?.pressed || ax < -0.55 ? 'left'
          : pad.buttons[15]?.pressed || ax > 0.55 ? 'right'
          : pad.buttons[12]?.pressed || ay < -0.55 ? 'up'
          : pad.buttons[13]?.pressed || ay > 0.55 ? 'down'
          : null;

        if (!dir) held = null;
        else if (dir !== held) {
          held = dir;
          nextDirAt = ts + 280;
          cbRef.current(dir);
        } else if (ts >= nextDirAt) {
          nextDirAt = ts + 90;
          cbRef.current(dir);
        }
      }
      raf = requestAnimationFrame(poll);
    };
    raf = requestAnimationFrame(poll);

    return () => {
      window.removeEventListener('keydown', onKey);
      cancelAnimationFrame(raf);
    };
  }, []);
}
