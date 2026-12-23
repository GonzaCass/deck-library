/**
 * Interface sounds. In the app SteamOS plays them (deck_library/ui_sound.py), because the compiled window has no
 * audio of its own; in a browser, or without a system player, Web Audio makes the same sounds here.
 */
import { playSystemSound } from './api';

class SoundEngine {
  private ctx: AudioContext | null = null;
  public enabled = true;
  public volume = 0.65;
  /** Set once the bridge says that it cannot play. */
  private local = false;

  private play(name: string, here: () => void) {
    if (!this.enabled || this.volume <= 0.01) return;
    if (this.local) { here(); return; }
    void playSystemSound(name, this.volume).then((played) => {
      if (played) return;
      this.local = played === false;
      here();
    });
  }

  private ensureContext(): AudioContext | null {
    if (!this.enabled || this.volume <= 0.01) return null;
    if (typeof window === 'undefined') return null;
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return null;
    if (!this.ctx) {
      try {
        this.ctx = new AudioCtx();
      } catch {
        return null;
      }
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  private tone(
    freqStart: number,
    freqEnd: number,
    durationSec: number,
    type: OscillatorType = 'sine',
    gainPeak = 0.14,
    delaySec = 0
  ) {
    const ctx = this.ensureContext();
    if (!ctx) return;
    const now = ctx.currentTime + delaySec;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freqStart, now);
    if (freqEnd !== freqStart) {
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, freqEnd), now + durationSec);
    }
    const peak = Math.max(0.0001, gainPeak * this.volume);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(peak, now + Math.min(0.012, durationSec * 0.25));
    gain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + durationSec + 0.015);
  }

  /** Soft crystalline tick when moving focus across cards or controls. */
  navTick() {
    this.play('navTick', () => {
      this.tone(540, 740, 0.042, 'triangle', 0.3);
      this.tone(1080, 1320, 0.028, 'sine', 0.13);
    });
  }

  /** Warm handheld confirmation chime when pressing A / clicking a primary control. */
  confirmChime() {
    this.play('confirmChime', () => {
      this.tone(523.25, 659.25, 0.075, 'sine', 0.34, 0);
      this.tone(783.99, 1046.5, 0.11, 'triangle', 0.27, 0.042);
    });
  }

  /** Gentle downward pitch swoop when pressing B / going back. */
  backSwoop() {
    this.play('backSwoop', () => {
      this.tone(460, 250, 0.095, 'sine', 0.33);
      this.tone(330, 195, 0.085, 'triangle', 0.17, 0.015);
    });
  }

  /** Crisp airy swoop when switching top navigation tabs with LB / RB. */
  tabWhoosh() {
    this.play('tabWhoosh', () => {
      this.tone(340, 620, 0.09, 'sine', 0.31);
      this.tone(680, 880, 0.07, 'triangle', 0.2, 0.03);
    });
  }

  /** Tactile bubble pop when toggling filters, switches, favorites, or profiles. */
  togglePop(active = true) {
    if (active) this.play('toggleOn', () => this.tone(480, 860, 0.06, 'sine', 0.33));
    else this.play('toggleOff', () => this.tone(640, 410, 0.06, 'sine', 0.27));
  }

  /** Joyful handheld startup chord when launching a game or native port. */
  launchFanfare() {
    this.play('launchFanfare', () => [523.25, 659.25, 783.99, 1046.5].forEach((n, idx) => {
      this.tone(n, n * 1.01, 0.18, idx % 2 === 0 ? 'triangle' : 'sine', 0.32, idx * 0.055);
    }));
  }

  /** Three rising notes when a long task ends well, also heard with the screen off. */
  doneChime() {
    this.play('doneChime', () => [659.25, 783.99, 1046.5].forEach((n, idx) => this.tone(n, n, idx === 2 ? 0.36 : 0.16, 'sine', 0.36, idx * 0.13)));
  }

  /** Muted low double-pulse for blocked actions. */
  errorBuzz() {
    this.play('errorBuzz', () => {
      this.tone(210, 165, 0.08, 'triangle', 0.32, 0);
      this.tone(175, 130, 0.1, 'triangle', 0.28, 0.09);
    });
  }
}

export const sound = new SoundEngine();
