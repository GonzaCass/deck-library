"""Requests, answers and the optional account, for the interface.

People can ask for a game or a port with or without an account. With one, they read the answers here. The verified
administrator account also gets the inbox. Nothing is stored locally except the session token kept by `community.Client`.
"""
from __future__ import annotations

import json
import pathlib
import threading
import time

from . import bug_report, i18n
from .auth_policy import account_uri
from .community import Client
from .installations import settings
from .models import atomic_json

PLATFORMS = ('Switch', 'Switch 2', 'PlayStation', 'Xbox', 'Wii / Wii U', 'PC (Windows)', 'Otra')
CATEGORIES = {'report': 'Reporte de problema', 'port': 'Port', 'emulated': 'Juego emulado', 'native': 'Juego nativo', 'minecraft': 'Instancia de Minecraft'}
STATES = {'new': 'Recibida', 'investigating': 'En estudio', 'fixed': 'Resuelta', 'declined': 'No se pudo'}
SERVER = 'https://presets.jokerlan.xyz'
LOGIN_SECONDS = 900


class Community:
    def __init__(self, store, demo: bool = False):
        self.store = store
        self.demo = demo
        self.lock = threading.Lock()
        self.login: dict = {}
        self.admin: tuple[str, bool] = ('', False)
        self.report: dict | None = None
        self.report_game = None

    def client(self) -> Client:
        return Client(self.store, settings(self.store).get('community_url', SERVER))

    def _reach(self, work):
        """One question to the server, with an error a person can act on."""
        if self.demo:
            raise ValueError('La demostración no se conecta al servidor de solicitudes.')
        try:
            return work()
        except ValueError:
            raise
        except OSError:
            raise ValueError('No se pudo conectar con el servidor de solicitudes. Revisar la conexión e intentar de nuevo.') from None

    def account(self) -> dict:
        session = {} if self.demo else self.client().session()
        login, token = session.get('login') or '', session.get('token') or ''
        if token and self.admin[0] != token:
            # Only the server says who the administrator is; the saved file alone never opens the inbox.
            try:
                value = self.client().me()
                self.admin = (token, bool(value.get('admin')))
                login = value.get('login') or login
            except ValueError:
                login = self.client().session().get('login') or ''
            except OSError:
                pass
        return {'login': login, 'admin': bool(login and self.admin[0] == token and self.admin[1])}

    def overview(self) -> dict:
        """Everything the Requests page shows."""
        account = self.account()
        result = {'account': account, 'platforms': [{'id': p, 'label': p} for p in PLATFORMS],
                  'categories': [{'id': k, 'label': v} for k, v in CATEGORIES.items()],
                  'states': [{'id': k, 'label': v} for k, v in STATES.items()],
                  'mine': [], 'unread': 0, 'inbox': [], 'pending': 0, 'error': ''}
        if not account['login']:
            return result
        try:
            client = self.client()
            value = self._reach(lambda: client.request('/v1/me/requests'))
            result.update(mine=value.get('requests', []), unread=int(value.get('unread') or 0))
            if account['admin']:
                inbox = self._reach(lambda: client.request('/v1/admin/requests')).get('requests', [])
                result.update(inbox=inbox, pending=sum(row.get('state') == 'new' for row in inbox))
        except ValueError as error:
            result['error'] = str(error)
        return result

    # --- account ---------------------------------------------------------------------------------

    def start_login(self) -> dict:
        value = self._reach(lambda: self.client().start('keycloak'))
        address = account_uri(value.get('verification_uri_complete') or value['verification_uri'], i18n.language())
        with self.lock:
            self.login = {'key': value['wait_key'], 'until': time.monotonic() + LOGIN_SECONDS}
        return {'code': str(value.get('user_code') or ''), 'address': account_uri(value['verification_uri'], i18n.language()),
                'link': address, 'interval': min(60, max(5, int(value.get('interval', 5))))}

    def poll_login(self) -> dict:
        with self.lock:
            login = dict(self.login)
        if not login:
            return {'state': 'idle'}
        if time.monotonic() > login['until']:
            self.cancel_login()
            raise ValueError('El código venció. Iniciar sesión de nuevo.')
        value = self._reach(lambda: self.client().poll(login['key']))
        if value.get('state') != 'connected':
            return {'state': 'waiting', 'interval': min(60, max(5, int(value.get('interval', 5))))}
        self.cancel_login()
        return {'state': 'connected', 'account': self.account()}

    def cancel_login(self) -> dict:
        with self.lock:
            self.login = {}
        return {'state': 'idle'}

    def logout(self) -> dict:
        try:
            self._reach(self.client().logout)
        except ValueError:
            pass  # the local session is already gone; the server forgets its side when it expires
        self.admin = ('', False)
        return {'account': {'login': '', 'admin': False}}

    # --- requests --------------------------------------------------------------------------------

    def create(self, body: dict) -> dict:
        from community.requests import fields
        category = str(body.get('category') or 'port')
        value = {'title': str(body.get('title') or '').strip(), 'category': category, 'platform': str(body.get('platform') or 'Otra'),
                 'repository': str(body.get('repository') or '').strip() if category == 'port' else '', 'details': str(body.get('details') or '').strip()}
        fields(value)
        if not value['details']:
            raise ValueError('Explicar el problema o lo que se necesita.')
        result = self._reach(lambda: self.client().request('/v1/requests', value))
        return {'id': str(result['id']), 'followed': bool(self.client().session().get('login'))}

    def mark_read(self, identifier: str, updated) -> dict:
        self._reach(lambda: self.client().request(f'/v1/me/requests/{self._id(identifier)}/read', {'updated': updated}))
        return {'read': True}

    def answer(self, identifier: str, state: str, note: str) -> dict:
        if state not in STATES:
            raise ValueError('Elegir un estado válido.')
        self._reach(lambda: self.client().request('/v1/admin/requests/' + self._id(identifier), {'state': state, 'note': str(note).strip()}))
        return {'sent': True}

    def delete(self, identifier: str) -> dict:
        identifier = self._id(identifier)
        self._reach(lambda: self.client().request(f'/v1/admin/requests/{identifier}/delete', {'confirm': identifier}))
        return {'deleted': True}

    def diagnostic(self, identifier: str) -> dict:
        value = self._reach(lambda: self.client().request(f'/v1/admin/requests/{self._id(identifier)}/diagnostic'))
        return {'content': json.dumps(value.get('report'), ensure_ascii=False, indent=2)}

    @staticmethod
    def _id(value) -> str:
        value = str(value)
        if not value.isalnum() or len(value) > 64:
            raise ValueError('Solicitud no válida.')
        return value

    # --- problem reports ---------------------------------------------------------------------------

    def prepare_report(self, body: dict) -> dict:
        """The exact report that would be sent. It is shown first, and only that one can be sent."""
        entry = next((e for e in self.store.load() if e.id == str(body.get('game') or '')), None)
        value = bug_report.collect(self.store, entry, bool(body.get('logs', True)))
        value.update(title=str(body.get('title') or '').strip()[:180], description=str(body.get('description') or '').strip()[:8000])
        value = bug_report.sanitize(value)
        bug_report.validate_report(value)
        self.report = value
        self.report_game = entry
        return {'content': json.dumps(value, ensure_ascii=False, indent=2), 'github': bug_report.issue_url(value)}

    def send_report(self) -> dict:
        if not self.report:
            raise ValueError('Preparar y revisar el reporte antes de enviarlo.')
        result = self.send(self.report)
        self._mark_reported(result['id'])
        self.report = None
        return result

    def _mark_reported(self, identifier: str) -> None:
        """The game page stops offering to report a crash that was already sent."""
        from . import runtime
        run = runtime.last_run(self.report_game, self.store) if self.report_game else {}
        if run.get('crashed'):
            atomic_json(runtime.status_path(self.report_game.id, self.store), {**run, 'reported': identifier})

    def send(self, value: dict) -> dict:
        """Send one report to the project's private inbox. It needs no account."""
        result = self._reach(lambda: self.client().request('/v1/bug-reports', value))
        return {'id': str(result['id']), 'followed': bool(self.client().session().get('login'))}

    def export_report(self, folder: str = '') -> dict:
        if not self.report:
            raise ValueError('Preparar y revisar el reporte antes de guardarlo.')
        target = pathlib.Path(folder).expanduser() if folder else pathlib.Path.home() / 'Downloads'
        target.mkdir(parents=True, exist_ok=True)
        path = target / time.strftime('deck-library-reporte-%Y%m%d-%H%M%S.zip')
        bug_report.export(self.report, path)
        return {'path': str(path)}
