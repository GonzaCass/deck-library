"""Tools of one port: where it is installed, how it starts, its variants and how to remove it."""
from __future__ import annotations

import hashlib
import json
import pathlib

from . import ports
from .ui_tools import accounts, action, done, field, heading, in_steam, info, link, pick_file, pick_folder, raw, row, rows, tool

ABOUT, INSTALL, REMOVE = 'Información', 'Instalación', 'Quitar'


def _installed(c): return bool(c.record)
def _managed(c): return bool(c.record) and not c.record.get('external_install')


def _entries(c):
    return [e for e in c.entries if e.metadata.get('port_repository', '').casefold() == c.item['repository'].casefold()]


@tool('fit', 'port', ABOUT, '¿Va a andar en mi Deck?', 'Una estimación, y otras versiones del mismo juego.')
class Fit:
    def form(c):
        from .port_variants import Index
        value = ports.compatibility(c.item)
        index = Index(c.state.catalog_cache, c.entries)
        found = index.assess(c.item, c.record.get('tag') if c.record else None)
        others = index.alternatives(c.item)
        fields = [heading('Posibilidad ' + value['level']), info('\n'.join(value['reasons']))]
        fields.append(info(found['label'] + (': ' + found['issue'] if found.get('issue') else ''), {'green': 'good', 'red': 'warn', 'yellow': 'warn'}.get(found['tone'], '')))
        if found.get('report'):
            report = found['report']
            fields.append(rows([row(report['name'] + ' · ' + report['version'], report['date'], report['fix'] + '\n' + report['result'] + '\n' + report['limitations'])]))
        fields += [heading('Otras versiones del mismo juego'), rows([row(i.get('name') or i['repository'], index.assess(i)['label'], i['repository'], [action('port:' + i['repository'], 'Ver')]) for i in others[:12]], 'No hay otras en la lista.')]
        return {'fields': fields}

    def run(c, name, progress, cancel):
        return done('', open_port=name.split(':', 1)[1], close=True)


def _own_way(c):
    """Ports with nothing to install here that the person can still get running."""
    if c.record:
        return False
    return (c.state.availability(c.item) or {}).get('status') in ('build', 'web', 'source', 'files', 'installer', 'windows-source')


@tool('own', 'port', INSTALL, 'Instalar por mi cuenta', 'Los pasos, y agregar el juego a la biblioteca al terminar.', when=_own_way)
class Own:
    def form(c):
        from . import port_guides, port_setup
        found = c.state.availability(c.item) or {}
        project, guide = port_guides.folder(c.item), port_guides.guide(c.repository)
        fields, ready = [], project.is_dir()
        if found.get('status') == 'build':
            fields.append(info('El juego se arma una sola vez, en el modo Escritorio y con una copia propia. Puede tardar horas. Deck Library no probó este armado en la Deck.'))
            fields.append(heading('1. Descargar el proyecto'))
            fields.append(rows([row('Descargado' if ready else 'Sin descargar', detail=str(project), actions=[action('terminal', 'Abrir terminal acá')] if ready else [action('download', 'Descargar', 'play', job=True)], ok=True if ready else None)]))
            fields.append(heading('2. Armar el juego'))
            if guide:
                own = port_setup.own_copies(c.item, c.entries, lambda p: p.suffix.lower().lstrip('.') in guide['types']) if guide['types'] else []
                game = c.value('copy') or next((r['path'] for r in own if r['match']), '')
                fields.append(info('SteamOS no trae compilador: estos comandos usan un Ubuntu aparte, sin modificar el sistema. Copiarlos y pegarlos juntos en la terminal.'))
                if guide['types']:
                    fields.append({**pick_file('copy', 'Copia propia del juego', guide['types'], game, 'Al elegirla aparecen los comandos.'), 'refresh': True})
                if game or not guide['types']:
                    fields.append({**raw(port_guides.commands(c.repository, project, game), 'Comandos'), 'copy': True})
                if guide.get('note'):
                    fields.append(info(guide['note'], 'warn'))
            else:
                fields.append(info('Este proyecto necesita varios pasos propios. Están en sus instrucciones.'))
            fields.append(link('Ver instrucciones del proyecto', found['url']))
        elif found.get('url'):
            fields += [heading('1. Descargar el juego'), link('Abrir su web', found['url'])]
        fields.append(heading('Agregar el juego' if found.get('status') != 'build' else '3. Agregar el juego'))
        built = port_guides.built(c.repository, project)
        if found.get('status') == 'build' or built:
            fields.append(rows([row(p.name, detail=str(p), actions=[action('use:' + str(p), 'Agregar', 'play')], ok=True) for p in built], 'Cuando esté armado, el ejecutable aparece acá.'))
        fields.append(pick_file('executable', 'Elegir el ejecutable a mano', ['*'], c.value('executable'), 'Un programa de Linux, un AppImage, un .sh o un .exe. No se mueve ni se borra.'))
        return {'fields': fields, 'actions': [action('add', 'Agregar el elegido'), action('refresh', 'Buscar de nuevo')]}

    def run(c, name, progress, cancel):
        from . import port_guides
        project = port_guides.folder(c.item)
        if name == 'download':
            port_guides.download(c.item, progress, cancel)
            return done('Proyecto descargado.')
        if name == 'terminal':
            port_guides.terminal(project)
            return done('Terminal abierta.')
        if name == 'refresh':
            return done('' if port_guides.built(c.repository, project) else 'Todavía no se encontró un ejecutable.')
        if name != 'add' and not name.startswith('use:'):
            raise ValueError('Acción no válida.')
        path = name.split(':', 1)[1] if name.startswith('use:') else str(c.path('executable', 'Elegir el ejecutable del juego.'))
        with c.state.lock:
            port_guides.add(c.item, c.store, path, project)
        return done('Juego agregado a la biblioteca.', close=True)


@tool('folder', 'port', INSTALL, 'Usar una instalación que ya tengo', 'Vincular una carpeta sin descargar el port de nuevo.')
class Folder:
    def form(c):
        from . import port_locations
        found = port_locations.candidates(c.repository, c.store)
        return {'fields': [rows([row(p.name, detail=str(p), actions=[action('use:' + str(p), 'Usar')]) for p in found], 'No se encontraron instalaciones. Elegir la carpeta a mano.'),
                           pick_folder('folder', 'Carpeta del port', c.value('folder')),
                           pick_file('executable', 'Programa que abre el juego (opcional)', ['*'], c.value('executable'), 'Solo si no se detecta solo.')],
                'actions': [action('link', 'Vincular esta carpeta', 'play')]}

    def run(c, name, progress, cancel):
        from . import port_locations
        path = name.split(':', 1)[1] if name.startswith('use:') else str(c.path('folder', 'Elegir la carpeta donde está instalado el port.'))
        port_locations.link(c.repository, path, c.store, item=c.item, executable=c.value('executable') or None)
        return done('Instalación vinculada.', close=True)


def _choosable(c):
    return not c.item.get('web') and not c.record.get('external_install') and c.item['repository'].casefold() != 'genrythefox0/project-2099'


@tool('version', 'port', INSTALL, 'Elegir la versión', 'Instalar una versión anterior si la última no anda bien.', when=_choosable)
class Version:
    def form(c):
        from .i18n import translate
        current = c.record.get('tag', '')
        try:
            found = ports.versions(c.item, c.store)
        except (OSError, ValueError) as error:
            return {'fields': [info('No se pudo consultar la lista de versiones.', 'warn'), info(error)]}
        lines = []
        for value in found:
            using = value['tag'] == current
            marks = (('En uso', using), ('Última', value['latest']), ('Preliminar', value['preview']), ('Windows con Proton', value['proton']))
            button = [] if using and not (value['latest'] and c.record.get('held')) else [action('latest' if value['latest'] else 'use:' + value['tag'], 'Usar')]
            lines.append(row(value['tag'], ' · '.join(translate(text) for text, shown in marks if shown), value['date'], button, True if using else None))
        fields = [info('Las partidas pasan a la versión elegida. Una versión anterior puede no abrir una partida hecha en otra más nueva; la versión que se reemplaza queda guardada.')]
        if c.record.get('held'):
            fields.append(info('Esta versión queda fija y no recibe actualizaciones. Para volver a recibirlas, elegir la última.'))
        else:
            fields.append(info('Una versión anterior queda fija: no se actualiza hasta elegir la última.'))
        return {'fields': [*fields, rows(lines, 'No hay versiones publicadas que se puedan instalar en la Deck.')]}

    def run(c, name, progress, cancel):
        if name != 'latest' and not name.startswith('use:'):
            raise ValueError('Acción no válida.')
        return done('', job=c.state.install_port(c.repository, version='' if name == 'latest' else name[4:]))


@tool('program', 'port', INSTALL, 'Programa que abre el juego', 'Cambiarlo si el port no arranca o abre otra cosa.', when=_installed)
class Program:
    def form(c):
        from .port_packages import rank_executables
        folder = ports.folder_for(c.record)
        names = (c.repository.rsplit('/', 1)[-1], c.item.get('name'), c.item.get('game_title'))
        found = list(dict.fromkeys(str(p if isinstance(p, str) else p.relative_to(folder) if p.is_absolute() else p).replace('\\', '/') for kind in ('linux', 'windows') for p in rank_executables(folder, names, kind)))
        current = c.record.get('executable', '')
        return {'fields': [rows([row(p, 'En uso' if p == current else '', actions=[] if p == current else [action('use:' + p, 'Usar')], ok=True if p == current else None) for p in found], 'No se encontraron programas en la carpeta.'),
                           pick_file('file', 'Otro archivo de la carpeta', ['*'], c.value('file'), str(folder))],
                'actions': [action('file', 'Usar este archivo', 'play')]}

    def run(c, name, progress, cancel):
        folder = ports.folder_for(c.record).resolve()
        if name == 'file':
            path = c.path('file', 'Elegir un archivo de la carpeta del port.').resolve()
            if not path.is_relative_to(folder):
                raise ValueError('Elegir un archivo de la carpeta del port: ' + str(folder))
            relative = path.relative_to(folder).as_posix()
        else:
            relative = name.split(':', 1)[1]
        record = ports.set_executable(c.repository, relative, c.store)
        c.state._add_port_entries(c.item, record)
        return done('Programa elegido: ' + relative)


@tool('compiled', 'port', INSTALL, 'Usar un juego ya compilado', 'La carpeta de Savage Wind que contiene extracted.', when=lambda c: _installed(c) and c.item['repository'].casefold() == 'revivedx/savagewindrecomp')
class Compiled:
    def form(c):
        return {'fields': [pick_folder('folder', 'Carpeta compilada', c.value('folder') or c.record.get('game_data_dir', ''))], 'actions': [action('save', 'Usar esta carpeta', 'play')]}

    def run(c, name, progress, cancel):
        from .switch_port import set_data
        set_data(c.repository, str(c.path('folder', 'Elegir la carpeta compilada.')), c.store)
        return done('Carpeta guardada.', close=True)


def _iso(c):
    from .iso_import import details
    return _managed(c) and c.record.get('configured') and details(ports.folder_for(c.record))


@tool('free-iso', 'port', INSTALL, 'Liberar el espacio de la ISO', 'El port ya tiene sus archivos: la ISO original se puede borrar.', when=_iso, tone='danger')
class FreeIso:
    def form(c):
        value = _iso(c)
        if not value:
            return {'fields': [info('No hay una ISO para borrar.')]}
        return {'fields': [info(f"Se liberan {value['size'] / 1024 ** 3:.1f} GB. Antes se comprueban los archivos extraídos. Guardar una copia en otro equipo si hiciera falta reinstalar."), raw(value['source'])],
                'actions': [action('delete', 'Borrar la ISO', 'danger', job=True, confirm='No se puede deshacer.')]}

    def run(c, name, progress, cancel):
        from .iso_import import remove_source
        size = remove_source(ports.folder_for(c.record), c.record, lambda event: progress(event.get('text') or 'Comprobando los archivos…') if isinstance(event, dict) else progress(event), cancel)
        return done(f'Se liberaron {size / 1024 ** 3:.1f} GB.')


@tool('shaders', 'port', INSTALL, 'Preparar los gráficos', 'Genera los shaders antes de jugar para evitar tirones.', when=lambda c: _installed(c) and c.item.get('setup') == 'wwhd')
class Shaders:
    def form(c):
        return {'fields': [info('Tarda varios minutos. Hacerlo en Modo Escritorio, con el juego cerrado y la Deck enchufada.')], 'actions': [action('prepare', 'Preparar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        progress('Preparando los gráficos…')
        result = ports.prepare_wwhd_shaders(progress=progress)
        if result['status'] in ('unavailable', 'failed', 'error'):
            raise ValueError(result['message'])
        return done(result['message'])


@tool('uninstall', 'port', REMOVE, 'Desinstalar', 'La carpeta se guarda aparte y se puede recuperar.', when=_managed, tone='danger')
class Uninstall:
    def form(c):
        return {'fields': [info('El port deja de aparecer en la biblioteca y en Steam. Su carpeta, con las partidas, se mueve a .deck-library-removed. No libera espacio.')],
                'actions': [action('uninstall', 'Desinstalar', 'danger')]}

    def run(c, name, progress, cancel):
        from .port_removal import in_use
        from .service import queue_removals
        if in_use([ports.folder_for(c.record)]):
            raise ValueError('Cerrar el juego antes de desinstalarlo.')
        shortcuts = [(str(e.metadata.get('steam_account') or ''), e.metadata['steam_appid']) for e in _entries(c) if in_steam(e)]
        result = ports.uninstall(c.repository, c.store)
        text = 'Desinstalado. Copia guardada en ' + result['backup'] if result['backup'] else 'Desinstalado.'
        for account, appid in shortcuts:
            found = accounts()
            if account or found:
                queue_removals([appid], pathlib.Path(account or found[0]), c.store)
        return done(text, gone=True, close=True)


@tool('erase', 'port', REMOVE, 'Borrar todo', 'Borra el port, sus versiones guardadas y sus datos.', when=_managed, tone='danger')
class Erase:
    def form(c):
        from . import port_removal
        try:
            value = port_removal.plan(c.repository, c.store)
        except ValueError as error:
            return {'fields': [info(str(error), 'warn')]}
        signature = hashlib.sha256(json.dumps(value['signature']).encode()).hexdigest()
        return {'fields': [info('Se borran estas carpetas y el acceso directo de Steam. No van a la papelera. Las partidas guardadas dentro de la carpeta del port también se borran.', 'warn'), raw('\n'.join(map(str, value['paths']))),
                           field('hidden', 'signature', '', signature), field('switch', 'sure', 'Quiero borrar estas carpetas', bool(c.value('sure', False)))],
                'actions': [action('erase', 'Borrar para siempre', 'danger', confirm='No se puede deshacer.')]}

    def run(c, name, progress, cancel):
        from . import port_removal
        if not c.value('sure', False):
            raise ValueError('Marcar la casilla para confirmar.')
        value = port_removal.plan(c.repository, c.store)
        if hashlib.sha256(json.dumps(value['signature']).encode()).hexdigest() != c.value('signature'):
            raise ValueError('Los archivos cambiaron. Abrir esta página de nuevo y revisarlos.')
        port_removal.execute(c.repository, c.store, expected=value)
        c.state._load_cached_updates()
        return done('Port borrado.', gone=True, close=True)

