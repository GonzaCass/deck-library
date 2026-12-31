"""Tools of one game: shortcut, Steam, settings, profiles, content, repairs and removal."""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil

from .models import atomic_json
from .ui_tools import (accounts, action, choice, done, field, heading, in_steam, info, link, open_program, pick_file, queued, raw, row, rows,
                       tool)
from .ui_tools_app import EdenVersion, Originals, _eden, shortcut_entry, shortcut_fields

PLAY, STEAM, SETTINGS, COMMUNITY, FILES, REPAIR = 'Abrir y ajustar', 'Steam', 'Ajustes del juego', 'Perfiles de la comunidad', 'Archivos', 'Reparar'


def _account(c) -> pathlib.Path:
    saved = c.entry.metadata.get('steam_account')
    if saved:
        return pathlib.Path(saved)
    found = accounts()
    if not found:
        raise ValueError('Iniciar sesión en Steam primero.')
    return found[0]


def _editable(c):
    return not c.entry.metadata.get('steam_store')


# --- shortcut and Steam -------------------------------------------------------------------------------

def _steam_shortcut(entry):
    """The live Steam shortcut of an entry that Steam owns."""
    from .steam_inventory import shortcuts
    found = next((s for s in shortcuts(entry.metadata['steam_account']) if s['appid'] == entry.metadata['steam_appid']), None)
    if found is None:
        raise ValueError('El acceso directo ya no existe en Steam. Buscar juegos nuevos para actualizar la biblioteca.')
    return found


@tool('edit', 'game', PLAY, 'Editar el juego', 'Nombre, archivo, emulador y comando.', when=lambda c: _editable(c) and c.entry.kind != 'steam')
class Edit:
    def form(c):
        return {'fields': shortcut_fields(c, c.entry), 'actions': [action('save', 'Guardar', 'play')]}

    def run(c, name, progress, cancel):
        entry = shortcut_entry(c, c.entry)
        entry.icon = c.entry.icon
        c.save_entry(entry)
        return done('Cambios guardados.', close=True)


@tool('steam-edit', 'game', STEAM, 'Editar el acceso de Steam', 'Programa, carpeta y opciones de lanzamiento.', when=lambda c: in_steam(c.entry))
class SteamEdit:
    def form(c):
        current = _steam_shortcut(c.entry)
        fields = [field('text', 'name', 'Nombre', c.value('name', c.entry.name)), field('text', 'exe', 'Programa', c.value('exe', current.get('exe', ''))),
                  field('text', 'startdir', 'Carpeta de inicio', c.value('startdir', current.get('startdir', ''))),
                  field('text', 'options', 'Opciones de lanzamiento', c.value('options', current.get('options', '')))]
        return {'fields': fields, 'actions': [action('save', 'Guardar', 'play')]}

    def run(c, name, progress, cancel):
        from .service import queue_entries
        from .steam_inventory import launch_command
        value = {**_steam_shortcut(c.entry), 'name': c.value('name') or c.entry.name, 'exe': c.value('exe'), 'startdir': c.value('startdir'), 'options': c.value('options')}
        if not value['exe']:
            raise ValueError('Escribir el programa que abre el juego.')
        entry = c.entry
        entry.name = value['name']
        if entry.kind == 'steam':
            entry.command = launch_command(value)
            entry.source = entry.command[0] if entry.command[0].startswith('/') else ''
            entry.metadata['steam_original'] = value
        else:
            entry.metadata['steam_override'] = value
        c.save_entry(entry)
        return done(queued(queue_entries([entry], _account(c), c.store)))


@tool('steam-art', 'game', STEAM, 'Imágenes en Steam', 'Portada, fondo, logotipo e icono del acceso directo.', when=lambda c: in_steam(c.entry))
class GameArt:
    def form(c):
        from . import steamart
        key = c.prefs.get('steamgriddb_key')
        have = steamart.existing(_account(c), c.entry.metadata['steam_appid'])
        slot = c.value('slot') or next((s for s, path in have.items() if path is None), 'portrait')
        fields = [choice('slot', 'Imagen', [(s, v[1] + (' · ya tiene' if have[s] else ' · falta')) for s, v in steamart.SLOTS.items()], slot, refresh=True)]
        if not key:
            return {'fields': fields + [info('Para buscar imágenes hace falta la clave gratuita de SteamGridDB, en Herramientas → Origen de las carátulas. Se puede usar un archivo propio.', 'warn'),
                                        pick_file('file', 'Archivo de imagen', ['png', 'jpg', 'jpeg', 'webp', 'ico'], c.value('file'))], 'actions': [action('file', 'Usar este archivo', 'play')]}
        title = c.value('title') or c.entry.name
        fields.append(field('text', 'title', 'Buscar como', title))
        found = steamart.find_games(key, title)
        game = c.value('match') if any(str(g['id']) == c.value('match') for g in found) else str(found[0]['id']) if found else ''
        if found:
            fields.append(choice('match', 'Resultado', [(g['id'], g['name']) for g in found], game, refresh=True))
            images = [{'id': item['url'], 'thumb': item['thumb'], 'label': item['author'] or steamart.SLOTS[slot][1]} for item in steamart.candidates(key, game, slot)]
            fields.append({'type': 'images', 'key': 'image', 'label': 'Elegir una imagen', 'images': images, 'text': 'No hay imágenes de este tipo.'})
        else:
            fields.append(info('Sin resultados. Probar con otro nombre.'))
        fields.append(pick_file('file', 'O un archivo propio', ['png', 'jpg', 'jpeg', 'webp', 'ico'], c.value('file')))
        return {'fields': fields, 'actions': [action('search', 'Buscar'), action('file', 'Usar el archivo')]}

    def run(c, name, progress, cancel):
        from . import steamart
        from .service import queue_art
        if name == 'search':
            return done()
        slot = c.value('slot') or 'portrait'
        if slot not in steamart.SLOTS:
            raise ValueError('Elegir una imagen.')
        if name == 'file':
            data = c.path('file', 'Elegir un archivo de imagen.').read_bytes()
            extension = steamart.image_type(data) if len(data) <= steamart.IMAGE_LIMIT else None
            if not extension:
                raise ValueError('Usar una imagen PNG, JPEG, WebP o ICO de hasta 20 MB.')
        else:
            url = c.value('image')
            if not str(url).startswith('https://'):
                raise ValueError('Elegir una imagen de la lista.')
            data, extension = steamart.fetch_image(url)
        appid = c.entry.metadata['steam_appid']
        staged = steamart.stage(c.store, appid, slot, data, extension)
        return done(queued(queue_art([{'appid': appid, 'slot': slot, 'source': staged}], _account(c), c.store)))


@tool('steam-controller', 'game', STEAM, 'Mando en Steam', 'Asignar la configuración recomendada o abrir la de Steam.', when=lambda c: c.entry.metadata.get('steam_appid') is not None)
class Controller:
    def form(c):
        from .steam_input import local_profiles
        found = local_profiles(c.entry)
        fields = [info('La configuración recomendada pasa los controles como un mando común. Se guarda cuando Steam se cierra.')]
        for profile in found:
            fields.append(rows([row(profile['title'], profile['controller'], '\n'.join(f'{name}: {bind}' for name, bind in profile['bindings'][:40]))]))
        return {'fields': fields, 'actions': ([] if c.entry.metadata.get('steam_store') else [action('assign', 'Usar la recomendada', 'play')]) + [action('open', 'Abrir en Steam')]}

    def run(c, name, progress, cancel):
        if name == 'open':
            open_program(['steam', f"steam://controllerconfig/{int(c.entry.metadata['steam_appid'])}"])
            return done('Se abrió la configuración del mando en Steam.')
        from .service import queue_controllers
        return done(queued(queue_controllers([c.entry.metadata['steam_appid']], _account(c), c.store)))


@tool('steam-remove', 'game', STEAM, 'Quitar de Steam', 'Borra solo el acceso directo. El juego sigue en la biblioteca.', when=lambda c: in_steam(c.entry), tone='danger')
class SteamRemove:
    def form(c):
        return {'fields': [info('El juego, las partidas y los ajustes no cambian.')], 'actions': [action('remove', 'Quitar de Steam', 'danger')]}

    def run(c, name, progress, cancel):
        from .service import queue_removals
        return done(queued(queue_removals([c.entry.metadata['steam_appid']], _account(c), c.store)), close=True)


# --- settings -------------------------------------------------------------------------------------------

def _proton(c):
    from . import proton_selection
    return proton_selection.mode(c.entry) in ('port', 'project2099', 'exe', 'steam')


@tool('proton', 'game', SETTINGS, 'Versión de Proton', 'La capa que abre los juegos de Windows.', when=_proton)
class Proton:
    def form(c):
        from . import proton_selection, proton_tools
        if proton_selection.mode(c.entry) == 'steam':
            return {'fields': [info('Este juego lo administra Steam. Se cambia en Propiedades → Compatibilidad.')], 'actions': [action('steam', 'Abrir en Steam')]}
        chosen = proton_selection.choice(c.entry)
        try:
            automatic = proton_selection.default_tool(c.entry).parent.name
        except ValueError:
            automatic = ''
        return {'fields': [choice('version', 'Versión', [('', 'Automática' + (f' ({automatic})' if automatic else ''))] + [(n, n) for n in proton_tools.installed()], c.value('version', chosen))],
                'actions': [action('save', 'Guardar', 'play')]}

    def run(c, name, progress, cancel):
        from . import proton_selection
        if name == 'steam':
            open_program(['steam', f"steam://gameproperties/{int(c.entry.metadata['steam_appid'])}"])
            return done('Se abrieron las propiedades del juego en Steam.')
        proton_selection.save(c.entry, c.value('version'), c.store)
        return done('Versión de Proton guardada.', close=True)


@tool('components', 'game', SETTINGS, 'Componentes de Windows', 'Bibliotecas que el juego necesita para abrir con Proton.', when=lambda c: _proton(c) or c.entry.source.lower().endswith('.exe'))
class Components:
    def form(c):
        from . import game_fixes, runtime_components
        value = runtime_components.inspect(c.entry, c.store)
        found = value['components']
        fields = [info(value['reason'], 'warn')] if value.get('reason') else []
        fields.append(rows([row(r['name'], 'Instalado' if r['state'] == 'present' else 'Falta', ', '.join(r['dlls']), ok=r['state'] == 'present') for r in found], 'No se detectaron componentes adicionales.'))
        fields.append(pick_file('executable', 'Revisar otro ejecutable', ['exe'], c.value('executable') or c.entry.metadata.get('dependency_executable', ''), 'Si el juego abre primero un lanzador.'))
        known = [r for fix in game_fixes.for_entry(c.entry) for r in fix.get('resources', [])]
        if known:
            fields += [heading('Arreglos conocidos')] + [link(r['name'], r['url'], r['notes']) for r in known]
        missing = [r['verb'] for r in found if r['state'] != 'present']
        return {'fields': fields, 'actions': ([action('install', 'Instalar los que faltan', 'play', job=True, disabled=not value.get('prefix'))] if missing else []) + [action('choose', 'Revisar este ejecutable')]}

    def run(c, name, progress, cancel):
        from . import runtime_components
        if name == 'choose':
            path = c.path('executable', 'Elegir un ejecutable .exe.')
            if path.suffix.lower() != '.exe':
                raise ValueError('Elegir un ejecutable .exe.')
            c.entry.metadata['dependency_executable'] = str(path)
            c.save_entry(c.entry)
            return done('Ejecutable revisado.')
        missing = [r['verb'] for r in runtime_components.inspect(c.entry, c.store)['components'] if r['state'] != 'present']
        runtime_components.prepare(c.entry, missing, c.store, progress=progress, cancel=cancel)
        return done('Componentes instalados.')


def _manual_values(c):
    from . import presets
    adapter = presets.adapter_for(c.entry)
    registry = presets.REGISTRY.get(adapter) or {}
    return adapter, {s: {k: rule for k, rule in options.items() if (adapter, s, k) not in presets.RETIRED} for s, options in registry.items()}


@tool('options', 'game', SETTINGS, 'Opciones avanzadas', 'Cada opción del emulador o del port, una por una.', when=lambda c: bool(_manual_values(c)[1]) and _manual_values(c)[0] != 'mgba')
class Options:
    def form(c):
        from . import presets
        from .profile_display import value_text
        from .setting_labels import SECTION_LABELS, SETTING_LABELS
        adapter, registry = _manual_values(c)
        current, labels, fields = presets.current_values(c.entry, c.eden), SETTING_LABELS.get(adapter, {}), []
        for section, options in registry.items():
            fields.append(heading(SECTION_LABELS.get(section, section)))
            for key, rule in options.items():
                label, hint = labels.get(key, (key, ''))
                name, now = f'{section}.{key}', current.get(section, {}).get(key)
                shown = '' if now is None else str(now).lower() if rule is bool else f'{now:g}' if isinstance(now, float) else str(now)
                if rule is bool:
                    fields.append(choice(name, label, [('', 'Del programa'), ('true', 'Activado'), ('false', 'Desactivado')], c.value(name, shown), hint))
                elif isinstance(rule[0], str):
                    fields.append(choice(name, label, [('', 'Del programa')] + [(v, value_text(adapter, key, v)) for v in rule], c.value(name, shown), hint))
                elif type(rule[0]) is int and rule[1] - rule[0] <= 24:
                    fields.append(choice(name, label, [('', 'Del programa')] + [(v, value_text(adapter, key, v)) for v in range(rule[0], rule[1] + 1)], c.value(name, shown), hint))
                else:
                    fields.append(field('number', name, label, c.value(name, shown), (hint + ' ' if hint else '') + f'De {rule[0]:g} a {rule[1]:g}.', min=rule[0], max=rule[1], step=1 if type(rule[0]) is int else 'any'))
        return {'fields': fields, 'actions': [action('save', 'Guardar opciones', 'play'), action('undo', 'Volver a los ajustes anteriores')]}

    def run(c, name, progress, cancel):
        from . import presets
        if name == 'undo':
            try:
                presets.restore(c.entry, c.store)
            except FileNotFoundError:
                raise ValueError('No hay ajustes anteriores guardados.') from None
            return done('Ajustes anteriores restaurados.')
        _adapter, registry = _manual_values(c)
        current, changes = presets.current_values(c.entry, c.eden), {}
        for section, options in registry.items():
            for key, rule in options.items():
                text = str(c.values.get(f'{section}.{key}', '')).strip()
                if not text:
                    continue
                value = presets.typed(rule, text)
                if value is None:
                    raise ValueError('Valor no válido: ' + key)
                if value != current.get(section, {}).get(key):
                    changes.setdefault(section, {})[key] = value
        if not changes:
            return done('No hay cambios para guardar.')
        presets.apply(c.entry, presets.manual_profile(c.entry, changes, c.eden), c.store, c.eden)
        return done(f'{sum(map(len, changes.values()))} opciones guardadas. Se guardó un respaldo.')


@tool('language', 'game', SETTINGS, 'Idioma del emulador', 'El idioma en que arranca el juego.', when=lambda c: c.entry.kind == 'emulated')
class Language:
    def form(c):
        from .emulator_settings import inspect_emulator
        value = inspect_emulator(c.entry, c.prefs)
        fields = [info(value['summary'].split('\n')[-1])]
        if value['languages']:
            fields.append(choice('language', 'Idioma del juego', list(value['languages'].items()), c.value('language') or value['language'] or ''))
        return {'fields': fields, 'actions': ([action('save', 'Guardar', 'play')] if value['languages'] else []) + [action('open', 'Abrir el emulador')]}

    def run(c, name, progress, cancel):
        from .discovery import available_emulators
        from .emulator_settings import inspect_emulator, set_language
        if name == 'open':
            program = available_emulators(preferences=c.prefs).get(inspect_emulator(c.entry, c.prefs)['slug'])
            if not program:
                raise ValueError('No se encontró el emulador. Elegirlo en Herramientas → Carpetas y emuladores.')
            open_program(program['command'])
            return done('Se abrió el emulador.')
        set_language(c.entry, c.value('language'), c.store, c.prefs)
        return done('Idioma guardado.', close=True)


# --- profiles ----------------------------------------------------------------------------------------------

@tool('profile-files', 'game', SETTINGS, 'Importar o exportar un perfil', 'Un archivo JSON con los ajustes de este juego.')
class ProfileFiles:
    def form(c):
        return {'fields': [pick_file('file', 'Perfil para importar', ['json'], c.value('file')), field('text', 'name', 'Nombre al exportar', c.value('name') or c.entry.name + ' — mis ajustes')],
                'actions': [action('import', 'Importar', 'play'), action('export', 'Exportar los ajustes actuales')]}

    def run(c, name, progress, cancel):
        from . import presets
        if name == 'import':
            path = c.path('file', 'Elegir el archivo del perfil.')
            try:
                value = presets.validate(json.loads(path.read_text(encoding='utf-8')))
            except (json.JSONDecodeError, KeyError, TypeError):
                raise ValueError('El archivo no es un perfil de Deck Library.') from None
            if not presets.compatible(c.entry, value):
                raise ValueError('Este perfil es de otro juego o de otro programa.')
            presets.import_preset(path, c.store)
            return done('Perfil importado. Aparece en la ficha del juego.', close=True)
        value = presets.export_current(c.entry, c.value('name') or c.entry.name, 'Usuario', c.store, c.eden)
        folder = pathlib.Path.home() / 'Downloads'
        target = folder / (value['id'] + '.json')
        atomic_json(target, value)
        return done('Guardado en ' + str(target))


def _shared(c):
    from . import presets
    return bool(presets.public_game_id(c.entry))


@tool('community', 'game', COMMUNITY, 'Perfiles compartidos', 'Ajustes que publicaron otras personas para este juego.', when=_shared)
class CommunityProfiles:
    def form(c):
        from .profile_display import title, value_text
        client = c.state.community.client()
        mine = c.value('list') == 'mine'
        signed = bool(client.session().get('login'))
        if mine and not signed:
            raise ValueError('Iniciar sesión en Solicitudes para ver los perfiles propios.')
        fields = [choice('list', 'Mostrar', [('all', 'De todas las personas'), ('mine', 'Los que publiqué')], 'mine' if mine else 'all', refresh=True)]
        c.found = {r['id']: r for r in c.state.community._reach(lambda: client.search(c.entry, mine))}
        listed = []
        for r in c.found.values():
            value = r['preset']
            stars = f"{r['rating']:.1f} de 5 ({r.get('ratings', 0)})" if r.get('rating') else 'Sin puntajes'
            detail = [value.get('objective', ''), value.get('notes', ''), *(f'{key}: {value_text(value["adapter"]["id"], key, v)}' for options in value['settings'].values() for key, v in options.items()), value.get('instructions', '')]
            actions = [action('use:' + r['id'], 'Usar', 'play', confirm='Se guarda un respaldo de los ajustes actuales.' if value['settings'] else ''), action('open:' + r['id'], 'Comentarios y puntaje')]
            listed.append(row(title(value), f"{r.get('author', '')} · {stars}", '\n'.join(filter(None, detail)), actions))
        opened = c.found.get(c.value('opened'))
        if opened:
            comments = c.state.community._reach(lambda: client.comments(opened))
            fields += [heading('Comentarios · ' + title(opened['preset'])),
                       rows([row(x.get('author') or x.get('login') or '', f"{x['rating']} de 5" if x.get('rating') else '', x.get('notes', '')) for x in comments], 'Todavía no hay comentarios.')]
            if signed:
                fields += [choice('rating', 'Puntaje', [(n, n) for n in range(5, 0, -1)], c.value('rating') or '5'), field('area', 'comment', 'Comentario (opcional)', c.value('comment'))]
        fields.append(rows(listed, 'Todavía no hay perfiles compartidos para este juego.'))
        return {'fields': fields, 'actions': [action('rate', 'Enviar puntaje', 'play')] if opened and signed else []}

    def run(c, name, progress, cancel):
        from . import presets
        if name.startswith('open:'):
            return done(values={'opened': name.split(':', 1)[1]})
        client = c.state.community.client()
        found = {r['id']: r for r in c.state.community._reach(lambda: client.search(c.entry, c.value('list') == 'mine'))}
        chosen = found.get(name.split(':', 1)[1] if ':' in name else c.value('opened'))
        if chosen is None:
            raise ValueError('El perfil ya no está publicado.')
        if name == 'rate':
            c.state.community._reach(lambda: client.rate(chosen, int(c.value('rating') or 5), c.value('comment')))
            return done('Puntaje enviado.')
        value = client.download(chosen)
        if not presets.automatic(value):
            return done('Este perfil es una guía: seguir los pasos que aparecen en su ficha.')
        presets.apply(c.entry, value, c.store, c.eden)
        return done('Perfil aplicado. Se guardó un respaldo.')


OBJECTIVES = ('Equilibrado', 'Rendimiento', 'Calidad', 'Personalizado')


@tool('publish', 'game', COMMUNITY, 'Compartir mis ajustes', 'Publicar los ajustes que mejor funcionaron en este juego.', when=_shared)
class Publish:
    def draft(c):
        """The profile as it would be sent, from the current settings plus what the person wrote."""
        from . import presets
        from .profile_capture import read_file, runtime_info
        game_id = presets.public_game_id(c.entry)
        try:
            value = presets.export_current(c.entry, c.entry.name, 'Usuario', c.store, c.eden)
        except (OSError, ValueError):
            stamp = hashlib.sha256((c.entry.id + datetime.datetime.now().isoformat()).encode()).hexdigest()[:24]
            value = {'schema_version': 1, 'id': 'draft-' + stamp, 'game': {'id': game_id, 'name': c.entry.name, 'platform': c.entry.platform},
                     'adapter': {'id': presets.adapter_for(c.entry), 'versions': ['unknown']}, 'hardware': ['steam-deck-lcd', 'steam-deck-oled'], 'tested': {'status': 'proposal'},
                     'settings': {}, 'runtime': runtime_info(c.entry)}
        if c.value('file'):
            value['settings'] = read_file(c.entry, c.path('file', ''))
        if value.get('instructions', '').startswith('Describir aquí'):
            value['instructions'] = ''
        return value

    def form(c):
        value = Publish.draft(c)
        runtime = value.get('runtime') or {}
        count = sum(map(len, value['settings'].values()))
        text = c.values.get('settings') if 'settings' in c.values and not c.value('file') else json.dumps(value['settings'], ensure_ascii=False, indent=2)
        signed = bool(c.state.community.client().session().get('login'))
        return {'fields': ([] if signed else [info('Iniciar sesión en Solicitudes para publicar.', 'warn')])
                + [info(f'{count} opciones leídas del juego.' if count else 'No hay opciones que se puedan leer solas. Escribir los pasos a mano.'),
                   field('text', 'name', 'Nombre del perfil', c.value('name') or c.entry.name + ' — mis ajustes'),
                   choice('objective', 'Objetivo', [(o, o) for o in OBJECTIVES], c.value('objective') or 'Personalizado'),
                   field('area', 'instructions', 'Pasos o ajustes manuales', c.value('instructions', value.get('instructions', '')), 'Es solo texto: nunca se ejecuta.'),
                   field('area', 'notes', 'Cómo funcionó', c.value('notes')),
                   choice('kind', 'Se ejecuta con', [('native', 'Linux'), ('proton', 'Proton'), ('steam', 'Steam')], c.value('kind') or runtime.get('kind', 'native')),
                   field('text', 'version', 'Versión de Proton', c.value('version', runtime.get('version', ''))),
                   field('text', 'program', 'Versión del emulador o port', c.value('program') or ', '.join(value['adapter']['versions'])),
                   field('text', 'launch', 'Opciones de lanzamiento', c.value('launch')),
                   pick_file('file', 'Leer ajustes de otro archivo (opcional)', ['ini', 'toml', 'cfg'], c.value('file')),
                   field('code', 'settings', 'Ajustes que se comparten', text)],
                'actions': [action('publish', 'Publicar', 'play', confirm='Cualquiera va a poder ver este perfil con el nombre de usuario de la cuenta. Revisar que no tenga rutas personales, correos ni claves.')] if signed else []}

    def run(c, name, progress, cancel):
        from . import presets
        value = Publish.draft(c)
        try:
            settings = json.loads(c.value('settings') or '{}')
        except json.JSONDecodeError:
            raise ValueError('Los ajustes no tienen un formato JSON válido.') from None
        client = c.state.community.client()
        login = client.session().get('login')
        if not login:
            raise ValueError('Iniciar sesión en Solicitudes para publicar.')
        value.update(name=c.value('name'), objective=c.value('objective') or 'Personalizado', author=login, settings=settings, instructions=c.value('instructions'), notes=c.value('notes'),
                     runtime={'kind': c.value('kind') or 'native', 'version': c.value('version'), 'launch_options': c.value('launch')})
        value['adapter']['versions'] = [v.strip() for v in c.value('program').split(',') if v.strip()] or ['unknown']
        presets.validate(value)
        c.state.community._reach(lambda: client.publish(value))
        return done('Perfil publicado.', close=True)


# --- files ----------------------------------------------------------------------------------------------------

@tool('content', 'game', FILES, 'Actualizaciones, DLC y mods', 'Contenido de Switch instalado en Eden.', when=lambda c: c.entry.kind == 'emulated' and c.entry.platform == 'Switch')
class Content:
    def form(c):
        from .content import switch_inventory
        value = switch_inventory(c.entry, config_dir=c.eden)
        fields = [info(('Identificador: ' + value['title_id'] + ' · ' if value['title_id'] else 'Sin identificador. Se agrega en Editar el acceso directo. ') + 'Base: ' + ('encontrada' if value['base']['available'] else 'no encontrada') + ', ' + value['base']['version'])]
        for key, label in (('updates', 'Actualizaciones'), ('dlc', 'DLC')):
            fields += [heading(label), rows([row(i['name'], i.get('version', ''), i['path'], [] if i['installed'] else [action('install:' + i['path'], 'Instalar en Eden', job=True)], bool(i['installed'])) for i in value[key]], 'No se encontraron.')]
        fields += [heading('Mods'), rows([row(i['name'], detail=i['path']) for i in value['mods']], 'No hay mods instalados.'),
                   field('switch', 'mods', 'Usar los mods al jugar', bool(c.value('mods', c.entry.mods))),
                   pick_file('file', 'Agregar una actualización o DLC (NSP), o un mod (ZIP)', ['nsp', 'zip'], c.value('file'))]
        return {'fields': fields, 'actions': [action('add', 'Agregar el archivo', 'play', job=True), action('mods', 'Guardar el uso de mods')]}

    def run(c, name, progress, cancel):
        from .content import install_mod_zip, install_nsp, nsp_identity, switch_id
        if name == 'mods':
            c.entry.mods = bool(c.value('mods'))
            c.save_entry(c.entry)
            return done('Guardado.')
        path = pathlib.Path(name.split(':', 1)[1]) if name.startswith('install:') else c.path('file', 'Elegir un NSP o un ZIP.')
        if path.suffix.lower() == '.zip':
            install_mod_zip(path, c.entry, c.store, c.eden)
            return done('Mod instalado.')
        identity = nsp_identity(path)
        if identity['base_id'] and identity['base_id'] != switch_id(c.entry):
            raise ValueError('El archivo es de otro juego.')
        if identity['kind'] == 'base':
            raise ValueError('Es el juego completo, no una actualización ni un DLC.')
        install_nsp(path, c.eden, progress)
        return done('Contenido instalado en Eden.')


tool('eden-version-game', 'game', REPAIR, 'Versión de Eden', 'Elegir con qué versión se abren los juegos de Switch.',
     when=lambda c: c.entry.kind == 'emulated' and c.entry.platform == 'Switch' and _eden(c))(EdenVersion)


def _linked(c):
    from . import originals
    return any(o.id == c.entry.id or any(p.id == c.entry.id for p in found) for o, found in originals.pairs(c.entries))


@tool('rom', 'game', FILES, 'ROM y port del mismo juego', 'Mostrar la ROM por separado, o quitarla.', when=_linked)
class Rom:
    def form(c): return Originals.form(c, c.entry.id)
    run = Originals.run


@tool('cover-file', 'game', FILES, 'Usar una imagen propia', 'Elegir la carátula desde un archivo.')
class CoverFile:
    def form(c):
        return {'fields': [pick_file('file', 'Imagen', ['png', 'jpg', 'jpeg', 'webp'], c.value('file'), 'Se ve mejor una imagen vertical de 600 × 900.')], 'actions': [action('save', 'Usar esta imagen', 'play')]}

    def run(c, name, progress, cancel):
        from .steamart import IMAGE_LIMIT, image_type
        path = c.path('file', 'Elegir una imagen.')
        data = path.read_bytes() if path.stat().st_size <= IMAGE_LIMIT else b''
        extension = image_type(data)
        if extension not in ('.png', '.jpg', '.webp'):
            raise ValueError('Usar una imagen PNG, JPEG o WebP de hasta 20 MB.')
        folder = c.store.root / 'covers'
        folder.mkdir(parents=True, exist_ok=True)
        # A new name for each image: the interface caches covers by address.
        target = folder / f'{c.entry.id}-{hashlib.sha256(data).hexdigest()[:8]}{extension}'
        shutil.copyfile(path, target)
        c.entry.cover = str(target)
        c.save_entry(c.entry)
        return done('Carátula cambiada.', close=True)


@tool('diagnostics', 'game', REPAIR, 'Revisar si puede abrir', 'Comprueba los archivos y muestra el último registro.')
class Diagnostics:
    def form(c):
        from .runtime import diagnostics
        issues, log = diagnostics(c.entry, c.store)
        return {'fields': [info('\n'.join(issues), 'warn') if issues else info('No se encontraron problemas para abrirlo.', 'good'), raw(log or 'Sin registros todavía.', 'Último registro')]}


@tool('delete', 'game', FILES, 'Borrar el juego', 'Borra los archivos del juego de la Deck.', when=lambda c: not c.entry.metadata.get('steam_store'), tone='danger')
class Delete:
    def form(c):
        from . import game_removal
        try:
            value = game_removal.plan(c.entry, c.store)
        except ValueError as error:
            return {'fields': [info(str(error), 'warn')], 'actions': []}
        signature = hashlib.sha256(json.dumps(value['signature']).encode()).hexdigest()
        return {'fields': [info('Se borran estos archivos y su acceso directo de Steam. No van a la papelera.', 'warn'), raw('\n'.join(map(str, value['paths']))),
                           field('hidden', 'signature', '', signature), field('switch', 'sure', 'Quiero borrar estos archivos', bool(c.value('sure', False)))],
                'actions': [action('delete', 'Borrar para siempre', 'danger', confirm='No se puede deshacer.')]}

    def run(c, name, progress, cancel):
        from . import game_removal
        if not c.value('sure', False):
            raise ValueError('Marcar la casilla para confirmar.')
        value = game_removal.plan(c.entry, c.store)
        if hashlib.sha256(json.dumps(value['signature']).encode()).hexdigest() != c.value('signature'):
            raise ValueError('Los archivos cambiaron. Abrir esta página de nuevo y revisarlos.')
        game_removal.execute(c.entry, c.store, expected=value)
        return done('Juego borrado.', gone=True, close=True)


# --- repairs of particular games ----------------------------------------------------------------------------------

@tool('gtaiv', 'game', REPAIR, 'Arreglo de GTA IV', 'Instala FusionFix y ajusta los gráficos para la Deck.', when=lambda c: bool(c.entry.metadata.get('gtaiv_root')))
class GtaIv:
    def form(c):
        from . import gtaiv
        installed = gtaiv.installed_release(c.entry.metadata['gtaiv_root'], c.store)
        return {'fields': [info('Instalado: FusionFix ' + installed if installed else 'FusionFix no está instalado por Deck Library.'),
                           choice('release', 'Versión', [('4.0.5', '4.0.5, probada'), (gtaiv.LATEST_VERSION, gtaiv.LATEST_VERSION + ', nueva')], c.value('release') or installed or '4.0.5'),
                           pick_file('settings', 'Archivo SETTINGS.CFG del juego', ['cfg'], c.value('settings') or c.entry.metadata.get('gtaiv_settings', ''), 'Se crea al abrir el juego una vez.'),
                           info('Se respaldan los ajustes anteriores. Cerrar el juego antes.')],
                'actions': [action('apply', 'Aplicar el arreglo', 'play', job=True)] + ([action('restore', 'Volver a los archivos anteriores', job=True)] if installed else [])
                + ([action('filter', 'Quitar el filtro de color', job=True)] if installed == gtaiv.LATEST_VERSION else [])}

    def run(c, name, progress, cancel):
        from . import gtaiv
        root = c.entry.metadata['gtaiv_root']
        if name == 'restore':
            gtaiv.restore(root, c.store, preserve_current_settings=True)
            return done('Archivos anteriores restaurados.')
        if name == 'filter':
            gtaiv.remove_color_filter(root, c.store)
            return done('Filtro de color quitado.')
        path = c.path('settings', 'Elegir SETTINGS.CFG. Abrir el juego una vez si todavía no existe.')
        progress('Descargando FusionFix…')
        gtaiv.apply(root, str(path), c.store, release=c.value('release') or '4.0.5')
        c.entry.metadata['gtaiv_settings'] = str(path)
        c.save_entry(c.entry)
        return done('Arreglo aplicado.')


def _bond(c):
    from . import broken_bond
    return broken_bond.status(c.entry, c.store)


@tool('broken-bond', 'game', REPAIR, 'Reparar Broken Bond', 'Usa la versión compatible con la Deck.', when=_bond)
class BrokenBond:
    def form(c):
        state = _bond(c)
        text = {'migrate': 'Esta versión no es compatible con la Deck. Se instala la compatible y se conservan los datos del juego.', 'update': 'Hay una versión que corrige problemas en la Deck.',
                'settings': 'Faltan los ajustes para la Deck.', 'applied': 'La reparación ya está aplicada.'}.get(state, '')
        return {'fields': [info(text)], 'actions': [action('repair', 'Reparar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import broken_bond
        broken_bond.repair(c.entry, c.store, progress=progress, cancel=cancel)
        return done('Broken Bond reparado.')


def _shattered(c):
    from . import shattered
    return shattered.matches(c.entry)


@tool('shattered', 'game', REPAIR, 'Reparar Shattered Dimensions', 'Instala los componentes que faltan para que abra con Proton 10.', when=_shattered)
class Shattered:
    def form(c):
        from . import shattered
        try:
            value = shattered.inspect(c.entry)
        except (OSError, ValueError) as error:
            return {'fields': [info(str(error), 'warn')]}
        return {'fields': [info('La reparación ya está aplicada.' if value['detected'] else 'Faltan componentes de Windows. Cerrar el juego antes de seguir.'),
                           choice('language', 'Idioma', [('keep', 'No cambiar'), ('ESN', 'Español')], c.value('language') or 'keep')], 'actions': [action('repair', 'Reparar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import shattered
        shattered.apply(c.entry, c.store, c.value('language') or 'keep', progress)
        return done('Shattered Dimensions reparado.')

