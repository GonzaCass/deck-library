"""Interface sounds played through SteamOS.

The compiled window ships without the GStreamer plugins WebKit needs for audio, and adding them would push the
package over the size older versions accept. The sounds are made here and written to one short-lived audio stream,
so a quick run of moves is heard on time instead of piling up.
"""
import array
import math
import shutil
import subprocess
import threading
import time

RATE = 48000
CHUNK = RATE // 100
#: Seconds without a sound before the audio stream closes.
IDLE = 12

# (from Hz, to Hz, seconds, wave, peak, delay)
SOUNDS = {
    'navTick': [(540, 740, 0.042, 'triangle', 0.30, 0), (1080, 1320, 0.028, 'sine', 0.13, 0)],
    'confirmChime': [(523.25, 659.25, 0.075, 'sine', 0.34, 0), (783.99, 1046.5, 0.11, 'triangle', 0.27, 0.042)],
    'backSwoop': [(460, 250, 0.095, 'sine', 0.33, 0), (330, 195, 0.085, 'triangle', 0.17, 0.015)],
    'tabWhoosh': [(340, 620, 0.09, 'sine', 0.31, 0), (680, 880, 0.07, 'triangle', 0.20, 0.03)],
    'toggleOn': [(480, 860, 0.06, 'sine', 0.33, 0)],
    'toggleOff': [(640, 410, 0.06, 'sine', 0.27, 0)],
    'launchFanfare': [(f, f * 1.01, 0.18, 'sine' if i % 2 else 'triangle', 0.32, i * 0.055) for i, f in enumerate((523.25, 659.25, 783.99, 1046.5))],
    'errorBuzz': [(210, 165, 0.08, 'triangle', 0.32, 0), (175, 130, 0.1, 'triangle', 0.28, 0.09)],
    'doneChime': [(659.25, 659.25, 0.16, 'sine', 0.36, 0), (783.99, 783.99, 0.16, 'sine', 0.36, 0.13), (1046.5, 1046.5, 0.36, 'triangle', 0.36, 0.26)],
}

PLAYERS = (
    ('pacat', ['--playback', '--raw', '--format=s16le', f'--rate={RATE}', '--channels=1', '--latency-msec=40', '--client-name=Deck Library']),
    ('pw-cat', ['--playback', '--raw', '--format=s16', f'--rate={RATE}', '--channels=1', '--latency=40ms', '-']),
    ('aplay', ['-q', '-t', 'raw', '-f', 'S16_LE', '-r', str(RATE), '-c', '1', '--buffer-time=60000']),
)


def render(name: str) -> array.array:
    """The samples of one sound at full volume."""
    notes = SOUNDS[name]
    out = [0.0] * (int(RATE * max(d + delay for _, _, d, _, _, delay in notes)) + 1)
    for start, end, seconds, wave, peak, delay in notes:
        count, first, phase = int(RATE * seconds), int(RATE * delay), 0.0
        attack = max(1, int(RATE * min(0.006, seconds * 0.2)))
        for i in range(count):
            phase += start * (end / start) ** (i / count) / RATE
            value = math.sin(2 * math.pi * phase) if wave == 'sine' else 1 - 4 * abs((phase + 0.25) % 1 - 0.5)
            fade = i / attack if i < attack else math.exp(-5 * (i - attack) / (count - attack)) * (1 - (i - attack) / (count - attack)) ** 0.5
            out[first + i] += value * peak * fade
    return array.array('f', out)


class Player:
    """One audio stream that opens with the first sound and closes after a while without any."""

    def __init__(self, command=None):
        self.command = command if command is not None else self.find()
        self.lock = threading.Lock()
        self.voices: list[list] = []
        self.cache: dict[str, array.array] = {}
        self.thread = None
        self.failures = 0

    @staticmethod
    def find():
        return next(([path, *options] for name, options in PLAYERS if (path := shutil.which(name))), None)

    def play(self, name: str, volume: float = 1.0) -> bool:
        if name not in SOUNDS:
            raise ValueError('Sonido no válido.')
        if not self.command or self.failures >= 3:
            return False
        volume = max(0.0, min(1.0, float(volume)))
        if name not in self.cache:
            self.cache[name] = render(name)
        with self.lock:
            # A held direction repeats the same tick: the newest one replaces what was left of the previous one.
            self.voices = [v for v in self.voices if v[0] != name][-3:] + [[name, 0, volume]]
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()
        return True

    def _mix(self) -> bytes:
        total = [0.0] * CHUNK
        with self.lock:
            for voice in self.voices:
                samples, at, volume = self.cache[voice[0]], voice[1], voice[2]
                for i, value in enumerate(samples[at:at + CHUNK]):
                    total[i] += value * volume
                voice[1] += CHUNK
            self.voices = [v for v in self.voices if v[1] < len(self.cache[v[0]])]
        return array.array('h', (int(max(-1.0, min(1.0, v)) * 32767) for v in total)).tobytes()

    def _run(self):
        process = None
        try:
            process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            started = quiet = time.monotonic()
            sent = 0
            while True:
                now = time.monotonic()
                if self.voices:
                    quiet = now
                with self.lock:
                    if not self.voices and now - quiet > IDLE:
                        self.thread = None
                        break
                # Stay a few hundredths ahead of the clock; more would be heard late.
                if (ahead := sent * CHUNK / RATE - (now - started)) > 0.03:
                    time.sleep(ahead - 0.02)
                    continue
                if ahead < -0.25:
                    started, sent = now, 0
                process.stdin.write(self._mix())
                process.stdin.flush()
                sent += 1
            self.failures = 0
        except OSError:
            self.failures += 1
            with self.lock:
                self.voices, self.thread = [], None
        finally:
            if process:
                try:
                    process.stdin.close()
                except OSError:
                    pass
                try:
                    process.wait(2)
                except subprocess.TimeoutExpired:
                    process.kill()
