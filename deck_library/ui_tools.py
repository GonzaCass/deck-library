"""Every function that needs a form, described as data so the interface draws them all with one component.

A tool has a scope ('app', 'game' or 'port'), a `form` that says what to show, and a `run` that does one of its actions.
Quick actions answer at once; the ones marked as a job run in the background like a port installation, with progress and cancel.
Nothing here writes to the interface: the modules that already did the work are reused as they are.
"""
from __future__ import annotations

import pathlib
import subprocess

from . import ports
from .installations import save_settings, settings
from .models import Entry

TOOLS: dict[str, 'Tool'] = {}
SCOPES = ('app', 'game', 'port', 'ps5')


class Tool:
    def __init__(self, ident, scope, group, label, text, when, form, run, tone):
        self.ident, self.scope, self.group, self.label, self.text = ident, scope, group, label, text
        self.when, self.form, self.run, self.tone = when, form, run, tone

    def card(self) -> dict:
        return {'id': self.ident, 'scope': self.scope, 'group': self.group, 'label': self.label, 'text': self.text, 'tone': self.tone}


def tool(ident, scope, group, label, text='', when=None, tone=''):
    """Register a class with `form(c)` and `run(c, action, progress, cancel)` as one tool."""
    def add(cls):
        TOOLS[ident] = Tool(ident, scope, group, label, text, when, cls.form, getattr(cls, 'run', None), tone)
        return cls
    return add


class Context:
    """What a tool can use: the store, the preferences, the values typed in the form and its game or port."""

    def __init__(self, state, scope='app', target='', values=None):
        self.state, self.store, self.scope, self.target = state, state.store, scope, target
        self.values = values if isinstance(values, dict) else {}
        self.prefs = settings(self.store)
        self._entries = None
        self.entry: Entry | None = None
        self.item: dict = {}
        if scope == 'game':
            self.entry = next((e for e in self.entries if e.id == target), None)
            if self.entry is None:
                raise KeyError(target)
        elif scope == 'port':
            self.item = state.catalog_by_repo.get(target.lower()) or ports.clean({'repository': target}) or {}
            if not self.item:
                raise KeyError(target)

    @property
    def entries(self) -> list[Entry]:
        if self._entries is None:
            self._entries = self.store.load()
        return self._entries

    @property
    def record(self) -> dict:
        from . import port_setup
        return port_setup.find_record(self.store, self.repository)[1] or {}

    @property
    def repository(self) -> str:
        """The repository as it is written in the installed record, which may differ in capitals from the catalogue."""
        from . import port_setup
        wanted = self.item.get('repository') or (self.entry.metadata.get('port_repository', '') if self.entry else '')
        return port_setup.find_record(self.store, wanted)[0] or wanted if wanted else ''

    def value(self, key, default=''):
        value = self.values.get(key, default)
        return value.strip() if isinstance(value, str) else value

    def path(self, key, message) -> pathlib.Path:
        raw = self.value(key)
        if not raw:
            raise ValueError(message)
        path = pathlib.Path(raw).expanduser()
        if not path.exists():
            raise ValueError('No se encuentra: ' + str(path))
        return path

    def save_prefs(self, **changes):
        with self.state.lock:
            self.prefs = {**settings(self.store), **changes}
            save_settings(self.prefs, self.store)

    def save_entry(self, entry):
        with self.state.lock:
            self.store.save([entry if e.id == entry.id else e for e in self.store.load()])
        self._entries = None

    def add_entry(self, entry) -> Entry:
        with self.state.lock:
            self.store.merge([entry])
        self._entries = None
        return next((e for e in self.entries if e.command == entry.command and e.kind == entry.kind), entry)

    @property
    def eden(self):
        return self.prefs.get('eden_config') or None


# --- form pieces ---------------------------------------------------------------------------------

def info(text, tone=''): return {'type': 'info', 'text': str(text), 'tone': tone}
def heading(text): return {'type': 'heading', 'text': text}
def raw(content, label=''): return {'type': 'raw', 'label': label, 'content': str(content)}
def rows(items, empty=''): return {'type': 'rows', 'rows': items, 'text': empty}
def row(title, note='', detail='', actions=(), ok=None, icon=None): return {'title': title, 'note': note, 'detail': detail, 'actions': list(actions), 'ok': ok, 'icon': icon}  # icon: a file or an address; '' shows the initial
def link(label, url, text=''): return {'type': 'link', 'label': label, 'url': url, 'text': text}


def field(kind, key, label, value='', hint='', **more):
    return {'type': kind, 'key': key, 'label': label, 'value': value, 'hint': hint, **more}


def pick_file(key, label, extensions=(), value='', hint=''): return field('file', key, label, value, hint, extensions=list(extensions))
def pick_folder(key, label, value='', hint=''): return field('folder', key, label, value, hint)


def choice(key, label, options, value='', hint='', refresh=False):
    return field('select', key, label, value, hint, options=[{'id': str(i), 'label': str(name)} for i, name in options], refresh=refresh)


def action(ident, label, tone='', job=False, confirm='', disabled=False):
    return {'id': ident, 'label': label, 'tone': tone, 'job': job, 'confirm': confirm, 'disabled': disabled}


def done(message='', **more): return {'message': message, **more}


def percent(progress, verb):
    """Turn the byte counters of the extractors into one readable line."""
    last = [-1]

    def report(event):
        if isinstance(event, dict):
            total = event.get('total') or 0
            if total:
                value = int(100 * event.get('done', 0) // total)
                if value != last[0]:
                    last[0] = value
                    progress(f'{verb}: {value} %')
            elif event.get('text'):
                progress(event['text'])
        else:
            progress(event)
    return report


def open_program(command):
    from .runtime import clean_environment
    subprocess.Popen(command, env=clean_environment(), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def accounts():
    from . import steam
    return steam.find_accounts()


def in_steam(entry) -> bool:
    return entry.metadata.get('steam_appid') is not None and not entry.metadata.get('steam_store')


def queued(result) -> str:
    """What happened with a change for Steam."""
    if result.get('state') == 'pending':
        return 'Se aplicará al cerrar Steam o al iniciar la próxima sesión.'
    return 'Sin cambios.' if result.get('state') == 'idle' else 'Cambios guardados en Steam.'


# --- the interface's entry points ----------------------------------------------------------------

def available(state, scope, target='') -> list[dict]:
    from . import ui_tools_app, ui_tools_game, ui_tools_port, ui_tools_ps5  # noqa: F401  (they register their tools)
    if scope not in SCOPES:
        raise ValueError('Sección no válida.')
    if state.demo and scope == 'game':
        return []  # its games are not in a real library
    c = Context(state, scope, target)
    found = []
    for item in TOOLS.values():
        if item.scope != scope:
            continue
        try:
            if item.when is None or item.when(c):
                found.append(item.card())
        except (OSError, ValueError, KeyError):
            continue  # a tool that cannot tell whether it applies is not offered
    return found


def _find(ident):
    from . import ui_tools_app, ui_tools_game, ui_tools_port, ui_tools_ps5  # noqa: F401
    if ident not in TOOLS:
        raise KeyError(ident)
    return TOOLS[ident]


def form(state, ident, target='', values=None) -> dict:
    item = _find(ident)
    built = item.form(Context(state, item.scope, target, values))
    return {**item.card(), 'target': target, 'fields': built.get('fields', []), 'actions': built.get('actions', []), 'intro': built.get('text', item.text)}


def run(state, ident, target='', name='', values=None, background=False) -> dict:
    """Do one action. Returns {'message', ...} at once, or {'job': …} when it continues in the background."""
    item = _find(ident)
    c = Context(state, item.scope, target, values)
    if item.run is None or not name:
        raise ValueError('Acción no válida.')
    if not background:
        return {'job': None, **(item.run(c, name, lambda text: None, None) or done())}

    def work(progress, cancel):
        result = item.run(c, name, progress, cancel) or done()
        return {'status': 'done', 'message': result.get('message') or 'Listo.', 'game_id': result.get('open_game', '')}

    owner = c.entry.name if c.entry else c.item.get('game_title') or c.item.get('name') if c.item else ''
    job = state._port_job({'repository': f'tool:{ident}:{target}', 'name': owner or item.label}, work, 'Preparando…')
    return {'job': job, 'message': ''}


__all__ = ['TOOLS', 'available', 'form', 'run', 'tool', 'Context']
