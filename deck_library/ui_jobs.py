"""The long tasks of the interface: what each one is doing, its log, and how it ended, also after closing the app."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time

from .models import atomic_json

LOG_LINES = 240
SAVED_LINES = 60
KEPT = 12
INTERRUPTED = 'Deck Library se cerró antes de terminar. Se puede volver a empezar.'


def percent_of(text: str):
    """The progress a line states, as a whole percentage, or None."""
    amount = re.search(r'(?<![\d.])(\d+) de (\d+) MB', text) or re.search(r'(?<![\d.])(\d{1,6})\s*/\s*(\d{1,6})(?![\d.])', text)
    if amount and 0 < int(amount[2]) >= int(amount[1]) and int(amount[2]) > 9:
        return int(amount[1]) * 100 // int(amount[2])
    found = re.search(r'(?<![\d.])(\d{1,3})(?:[.,]\d+)?\s?%', text)
    return int(found[1]) if found and int(found[1]) <= 100 else None


def _same_step(a: str, b: str) -> bool:
    """Two lines that differ only in their numbers, such as a download moving on."""
    return re.sub(r'[\d.,]+', '#', a) == re.sub(r'[\d.,]+', '#', b)


def note(job: dict, text: str):
    """Add one line to the log. A step that repeats with other numbers updates its line."""
    text = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', text).strip()[:300]
    if not text:
        return
    line = [int(time.time() - job['started_at']), text]
    log = job['log']
    if log and _same_step(log[-1][1], text):
        log[-1] = line
    else:
        log.append(line)
        del log[:-LOG_LINES]


def shown(job: dict, log: bool = False) -> dict:
    """What the interface receives. The log only travels to the window that shows it."""
    value = {k: v for k, v in job.items() if k != 'log'}
    value['elapsed'] = int((job.get('finished_at') or time.time()) - job['started_at'])
    if log:
        value['log'] = [list(line) for line in job.get('log', [])]
    return value


def load(path) -> dict[str, dict]:
    """Tasks whose ending nobody has seen yet. One that was still running was cut short when the app closed."""
    try:
        rows = json.loads(path.read_text(encoding='utf-8'))
        rows = [r for r in rows if isinstance(r, dict) and r.get('repository') and isinstance(r.get('log'), list) and r.get('started_at')]
    except (OSError, ValueError, AttributeError, TypeError):
        return {}
    jobs = {}
    for job in rows:
        if job.get('status') == 'running':
            job.update(status='error', message=INTERRUPTED, finished_at=job.get('updated_at') or job['started_at'], seen=False, percent=None)
        if not job.get('seen'):
            jobs[job['repository'].lower()] = job
    return jobs


def save(path, jobs: dict[str, dict]):
    rows = sorted(jobs.values(), key=lambda j: j['started_at'])[-KEPT:]
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(path, [{**j, 'log': j['log'][-SAVED_LINES:], 'updated_at': time.time()} for j in rows])


def notify(job: dict):
    """A desktop notice when a long task ends. Game Mode has no such notices; the window tells it there."""
    program = shutil.which('notify-send')
    if not program or 'gamescope' in os.environ.get('XDG_CURRENT_DESKTOP', '').lower() or job['finished_at'] - job['started_at'] < 20:
        return
    from .i18n import translate
    command = [program, '--app-name=Deck Library', '--icon=deck-library', str(job['name']), translate(str(job['message']))]

    def show():
        try:
            subprocess.run(command, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
    threading.Thread(target=show, daemon=True).start()
