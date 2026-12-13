/**
 * Zero-latency procedural Web Audio API sound engine inspired by Steam Deck / Switch 2 handheld UI.
 * Synthesizes crisp, gentle, non-fatiguing tactile sounds with zero external audio assets.
 */

class SoundEngine {
  private ctx: AudioContext | null = null;
  public enabled = true;
  public volume = 0.65;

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
    this.tone(540, 740, 0.042, 'triangle', 0.11);
    this.tone(1080, 1320, 0.028, 'sine', 0.05);
  }

  /** Warm handheld confirmation chime when pressing A / clicking a primary control. */
  confirmChime() {
    this.tone(523.25, 659.25, 0.075, 'sine', 0.15, 0);
    this.tone(783.99, 1046.5, 0.11, 'triangle', 0.12, 0.042);
  }

  /** Gentle downward pitch swoop when pressing B / going back. */
  backSwoop() {
    this.tone(460, 250, 0.095, 'sine', 0.14);
    this.tone(330, 195, 0.085, 'triangle', 0.07, 0.015);
  }

  /** Crisp airy swoop when switching top navigation tabs with LB / RB. */
  tabWhoosh() {
    this.tone(340, 620, 0.09, 'sine', 0.11);
    this.tone(680, 880, 0.07, 'triangle', 0.07, 0.03);
  }

  /** Tactile bubble pop when toggling filters, switches, favorites, or profiles. */
  togglePop(active = true) {
    if (active) {
      this.tone(480, 860, 0.06, 'sine', 0.14);
    } else {
      this.tone(640, 410, 0.06, 'sine', 0.11);
    }
  }

  /** Joyful handheld startup chord when launching a game or native port. */
  launchFanfare() {
    const notes = [523.25, 659.25, 783.99, 1046.5];
    notes.forEach((n, idx) => {
      this.tone(n, n * 1.01, 0.18, idx % 2 === 0 ? 'triangle' : 'sine', 0.14, idx * 0.055);
    });
  }

  /** Muted low double-pulse for blocked actions. */
  errorBuzz() {
    this.tone(210, 165, 0.08, 'sawtooth', 0.07, 0);
    this.tone(175, 130, 0.1, 'sawtooth', 0.06, 0.09);
  }
}

export const sound = new SoundEngine();
