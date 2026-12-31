"""Tools that do not belong to one game: adding games, extracting originals, Steam, folders, options and help."""
from __future__ import annotations

import json
import pathlib
import shlex

from . import layout, ports
from .models import Entry
from .ui_tools import (accounts, action, choice, done, field, heading, in_steam, info, link, percent, pick_file, pick_folder, queued,
                       raw, row, rows, tool)

ADD, FILES, STEAM, APP, HELP = 'Agregar', 'Archivos de juegos', 'Steam', 'Deck Library', 'Ayuda'
APP_DIR = pathlib.Path(__file__).resolve().parent.parent


# --- add -----------------------------------------------------------------------------------------

def shortcut_fields(c, existing=None):
    from .discovery import available_emulators
    emulators = available_emulators(preferences=c.prefs)
    default = ('emulated' if existing.kind == 'emulated' else 'custom') if existing else 'port'
    kind = c.value('kind') or default
    fields = [choice('kind', 'Tipo', [('port', 'Port o programa de Linux'), ('emulated', 'Juego emulado'), ('custom', 'Comando personalizado')], kind, refresh=True),
              field('text', 'name', 'Nombre', c.value('name', existing.name if existing else ''))]
    if kind != 'custom':
        fields.append(pick_file('source', 'Juego o programa', ['*'], c.value('source', existing.source if existing else '')))
    if kind == 'emulated':
        fields.append(choice('emulator', 'Emulador', [(k, v['name']) for k, v in emulators.items()], c.value('emulator') or next(iter(emulators), ''),
                             '' if emulators else 'No se encontró ningún emulador. Elegirlo en Carpetas y emuladores.'))
    if kind == 'custom':
        fields.append(field('text', 'command', 'Comando', c.value('command', shlex.join(existing.command) if existing else ''),
                            'Por ejemplo: /ruta/lanzador --opcion "ruta del juego". Un programa de Windows necesita un lanzador de Wine o Proton.'))
    fields.append(field('text', 'game_id', 'Identificador del juego (opcional)', c.value('game_id', existing.game_id if existing else ''), 'Title ID, ID de Wii o identificador del port.'))
    return fields


def shortcut_entry(c, existing=None) -> Entry:
    from .discovery import SYSTEMS, available_emulators, nice_name
    kind = c.value('kind') or 'port'
    source = '' if kind == 'custom' else str(c.path('source', 'Elegir el juego o el programa que se va a abrir.'))
    platform = existing.platform if existing else 'Linux'
    if kind == 'port':
        command = [source]
    elif kind == 'emulated':
        emulators = available_emulators(preferences=c.prefs)
        key = c.value('emulator')
        if key not in emulators:
            raise ValueError('Elegir un emulador instalado.')
        command = emulators[key]['command'] + emulators[key]['flags'] + [source]
        platform = next(v[0] for v in SYSTEMS.values() if v[1] == key)
    else:
        command = shlex.split(c.value('command'))
        source, platform = existing.source if existing else '', existing.platform if existing else 'Personalizado'
        if not command:
            raise ValueError('Escribir el comando que abre el juego.')
    name = c.value('name') or (nice_name(pathlib.Path(source)) if source else '')
    if not name:
        raise ValueError('Escribir el nombre del juego.')
    metadata = {**(existing.metadata if existing else {}), 'manual_command': True}
    return Entry(name, command, kind, platform, source, mods=existing.mods if existing else True, id=existing.id if existing else '',
                 game_id=c.value('game_id'), cover=existing.cover if existing else '', metadata=metadata)


@tool('add-game', 'app', ADD, 'Agregar un juego', 'Un programa, un juego emulado o un comando que la búsqueda no encontró.')
class AddGame:
    def form(c):
        return {'fields': shortcut_fields(c), 'actions': [action('save', 'Agregar a la biblioteca', 'play')]}

    def run(c, name, progress, cancel):
        entry = shortcut_entry(c)
        return done('Juego agregado.', open_game=c.add_entry(entry).id, close=True)


@tool('add-repository', 'app', ADD, 'Agregar un port de GitHub', 'Un proyecto que todavía no está en la lista, con paquete para Linux o Windows.')
class AddRepository:
    def form(c):
        own = [p for p in c.prefs.get('custom_ports', []) if p.get('repository')]
        return {'fields': [field('text', 'repository', 'Dirección del proyecto', c.value('repository'), 'https://github.com/usuario/proyecto o usuario/proyecto'),
                           field('text', 'name', 'Nombre (opcional)', c.value('name')),
                           choice('category', 'Consola', [(v, v) for v in ('PC', 'PlayStation', 'PlayStation 2', 'Nintendo 64', 'GameCube', 'Wii', 'Switch', 'Switch 2', 'Xbox', 'Xbox 360', 'Otros')], c.value('category') or 'PC'),
                           field('text', 'note', 'Nota (opcional)', c.value('note'), 'Por ejemplo: necesita el disco original.'),
                           field('switch', 'force', 'Agregarlo aunque no tenga un paquete listo', bool(c.value('force', False)))]
                + ([heading('Agregados antes'), rows([row(p.get('name') or p['repository'], detail=p['repository'], actions=[action('remove:' + p['repository'], 'Quitar de la lista', 'danger')]) for p in own])] if own else []),
                'actions': [action('save', 'Agregar a la lista', 'play')]}

    def run(c, name, progress, cancel):
        custom = list(c.prefs.get('custom_ports', []))
        if name.startswith('remove:'):
            repository = name.split(':', 1)[1]
            c.save_prefs(custom_ports=[p for p in custom if str(p.get('repository', '')).lower() != repository.lower()])
            c.state.reload_catalog()
            return done('Quitado de la lista. Lo ya instalado no cambia.')
        from .port_packages import select
        parsed = ports.parse_repository(c.value('repository'))
        if not parsed:
            raise ValueError('Dirección no válida. Usar https://github.com/usuario/proyecto o usuario/proyecto.')
        try:
            asset = select(ports.release_for(parsed).get('assets', []))
        except Exception as error:
            raise ValueError('No se pudo consultar el proyecto: ' + str(error)) from None
        if asset is None and not c.value('force', False):
            raise ValueError('La última versión no trae un paquete para Linux ni para Windows. Se puede agregar igual con la opción de abajo.')
        clean = ports.clean({'repository': parsed, 'name': c.value('name') or parsed.split('/')[1], 'category': c.value('category') or 'PC', 'note': c.value('note')}, '', 'Agregado')
        custom = [p for p in custom if str(p.get('repository', '')).lower() != parsed.lower()]
        custom.append({'repository': clean['repository'], 'name': clean['name'], 'category': clean['list'], 'note': clean['note'], 'folderName': clean['folder']})
        c.save_prefs(custom_ports=custom)
        c.state.reload_catalog()
        return done(clean['name'] + ' agregado a la lista.', open_port=clean['repository'], close=True)


@tool('project2099', 'app', ADD, 'Preparar Spider-Man: Edge of Time', 'Instala Project-2099 con una copia propia de Xbox 360.')
class Project2099:
    def form(c):
        return {'fields': [info('Hace falta la versión de Xbox 360; la de PS3 no sirve. Descarga la última versión, comprueba los archivos y la instala en español con Proton.'),
                           pick_file('source', 'Copia de Xbox 360 (ISO, ZIP o 7z)', ['iso', 'zip', '7z'], c.value('source')),
                           field('text', 'folder', 'Carpeta de destino, vacía', c.value('folder') or str(pathlib.Path.home() / 'ports/project2099'))],
                'actions': [action('install', 'Instalar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import project2099
        source = c.path('source', 'Elegir la copia de Xbox 360.')
        entry = project2099.prepare(str(source), c.value('folder'), c.store, percent(progress, 'Copiando'), cancel)
        return done('Instalado. Se puede agregar a Steam desde su ficha.', open_game=getattr(entry, 'id', ''))


@tool('mario-kart-wii', 'app', ADD, 'Preparar Mario Kart Wii', 'Compila el juego de Wii para la Deck a partir de una imagen propia.')
class MarioKartWii:
    def form(c):
        return {'fields': [info('Hace falta una imagen limpia de Mario Kart Wii europeo (RMCP01). Descarga el instalador oficial y, si falta, el entorno de compilación. Usa unos 20 GB mientras trabaja, tarda bastante y no toca una instalación existente.'),
                           pick_file('image', 'Imagen de Mario Kart Wii', ['iso', 'rvz', 'wbfs', 'gcz'], c.value('image')),
                           pick_file('setup', 'Instalador oficial ya descargado (opcional)', ['appimage'], c.value('setup'))],
                'actions': [action('install', 'Preparar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import setup_wii
        image = c.path('image', 'Elegir la imagen de Mario Kart Wii.')
        setup_wii.check_image(str(image))
        setup_wii.install(str(image), c.store, c.value('setup') or None, progress, cancel)
        return done('Mario Kart Wii ya está en la biblioteca.')


@tool('import-pc', 'app', ADD, 'Importar un paquete de la PC', 'Abre un juego guardado por Deckstop en una carpeta o en un disco.')
class ImportPc:
    def form(c):
        return {'fields': [pick_file('manifest', 'Archivo deck-library-transfer.json', ['json'], c.value('manifest'))], 'actions': [action('import', 'Importar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from .pc_transfer import import_bundle
        manifest = c.path('manifest', 'Elegir el archivo deck-library-transfer.json del paquete.')
        report = percent(progress, 'Copiando')
        entry = import_bundle(str(manifest), c.store, lambda finished, total: report({'done': finished, 'total': total}))
        return done('Juego importado.', open_game=getattr(entry, 'id', ''))


# --- game files -----------------------------------------------------------------------------------

def extraction(c, key, label, extensions, preference, default):
    root = c.value('root') or c.prefs.get(preference) or str(default)
    return [pick_file(key, label, extensions, c.value(key)), pick_folder('root', 'Carpeta de destino', root, 'Se crea dentro una carpeta con el nombre del archivo.')]


def extracted(c, result, note=''):
    return done(f"{note}Listo en {result['path']} · {result['files']} archivos · {result['size'] / 1024 ** 3:.1f} GB", folder=result['path'])


@tool('extract-iso', 'app', FILES, 'Extraer una ISO', 'De Xbox, Xbox 360 o PlayStation 3 a una carpeta. La ISO no cambia.')
class ExtractIso:
    def form(c):
        return {'fields': [info('Se comprueba cada archivo. Las ISO de PS3 tienen que estar descifradas. GameCube, Wii y las demás consolas no se admiten.')]
                + extraction(c, 'source', 'Imagen ISO', ['iso', 'xiso'], 'iso_root', layout.folder('iso')),
                'actions': [action('extract', 'Extraer', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from .iso_import import extract_folder
        source, root = c.path('source', 'Elegir la ISO.'), pathlib.Path(c.value('root')).expanduser()
        c.save_prefs(iso_root=str(root))
        return extracted(c, extract_folder(source, root, percent(progress, 'Extrayendo'), cancel))


@tool('extract-nup', 'app', FILES, 'Extraer un NUP', 'Archivos .nup de Switch o Switch 2 a una carpeta. El .nup no cambia.')
class ExtractNup:
    def form(c):
        return {'fields': [info('Ya viene sin cifrar: no hacen falta prod.keys.')]
                + extraction(c, 'source', 'Archivo NUP', ['nup'], 'nup_root', layout.folder('roms') / 'switch2')
                + [field('switch', 'merge', 'Aplicar la actualización sobre el juego', bool(c.value('merge', True)), 'Deja una sola carpeta exefs y romfs, que es lo que piden los ports.')],
                'actions': [action('extract', 'Extraer', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from .nup import extract_folder
        source, root = c.path('source', 'Elegir el archivo .nup.'), pathlib.Path(c.value('root')).expanduser()
        c.save_prefs(nup_root=str(root))
        result = extract_folder(source, root, percent(progress, 'Extrayendo'), cancel, merge=bool(c.value('merge', True)))
        return extracted(c, result, (result.get('title') + ' · ') if result.get('title') else '')


@tool('convert-switch', 'app', FILES, 'Convertir un XCI o NSP', 'A la carpeta con exefs y romfs que piden algunos ports de Switch.')
class ConvertSwitch:
    def form(c):
        from . import switch_extract as sx
        found = sx.find_keys(extra=[c.prefs.get('switch_keys') or ''])
        root = c.value('root') or c.prefs.get('switch_root') or str(sx.default_root())
        left = sx.leftovers(root) if pathlib.Path(root).is_dir() else []
        return {'fields': [info('Hace falta el archivo prod.keys de la consola propia. Solo se lee en este equipo: no se copia ni se envía.'),
                           pick_file('game', 'Juego (XCI o NSP)', ['xci', 'nsp'], c.value('game')),
                           pick_file('update', 'Actualización (opcional)', ['nsp', 'xci'], c.value('update')),
                           pick_file('keys', 'Claves (prod.keys)', ['keys'], c.value('keys') or (str(found[0]) if found else ''), 'Encontradas en la Deck.' if found else ''),
                           pick_folder('root', 'Carpeta de destino', root)]
                + ([info(f'Quedaron archivos temporales de conversiones anteriores: {sum(size for _, size in left) / 1024 ** 3:.1f} GB.')] if left else []),
                'actions': [action('convert', 'Convertir', 'play', job=True)]
                + ([action('clean', 'Borrar temporales', 'danger', confirm='Se borran los archivos temporales y las copias de conversiones anteriores. El juego convertido y los originales no se tocan.')] if left else [])}

    def run(c, name, progress, cancel):
        from . import switch_extract as sx
        root = c.value('root') or str(sx.default_root())
        if name == 'clean':
            return done(f'Se liberaron {sx.clean(root) / 1024 ** 3:.1f} GB.')
        game, keys = c.path('game', 'Elegir el XCI o NSP del juego.'), c.path('keys', 'Elegir el archivo prod.keys.')
        sx.check_keys(str(keys))
        c.save_prefs(switch_root=root, switch_keys=str(keys))
        converter = sx.tool_path(c.store, c.prefs) or sx.fetch_nstool(c.store, progress=progress, cancel=cancel)
        return extracted(c, sx.Job(converter, str(keys), progress=progress, cancel=cancel).convert(str(game), root, c.value('update') or None, None))


@tool('originals', 'app', FILES, 'ROMs y ports del mismo juego', 'Mostrar la ROM por separado, o quitarla para liberar espacio.')
class Originals:
    def form(c, only=''):
        from . import originals
        separate = set(c.prefs.get('unlinked_originals', []))
        found = [(o, p) for o, p in originals.pairs(c.entries) if not only or o.id == only or any(v.id == only for v in p)]
        listed = [row(o.name, 'Port: ' + ', '.join(p.name for p in linked), o.source,
                      [action('toggle:' + o.id, 'Ocultar la ROM' if o.id in separate else 'Mostrar la ROM en la biblioteca'),
                       action('trash:' + o.id, 'Enviar a la papelera', 'danger', confirm='Puede hacer falta para reconstruir el port en futuras actualizaciones. Las partidas del port se conservan.')]) for o, linked in found]
        return {'fields': [info('La ROM se agrupa con el port para no mostrar el juego dos veces.'), rows(listed, 'No hay ROMs asociadas a ports instalados.')]}

    def run(c, name, progress, cancel):
        from . import originals
        what, identifier = name.split(':', 1)
        original = next((e for e in c.entries if e.id == identifier), None)
        if original is None:
            raise ValueError('El juego ya no está en la biblioteca.')
        if what == 'toggle':
            separate = set(c.prefs.get('unlinked_originals', []))
            shown = identifier not in separate
            separate.symmetric_difference_update({identifier})
            c.save_prefs(unlinked_originals=sorted(separate), hidden_originals=[i for i in c.prefs.get('hidden_originals', []) if i != identifier])
            return done('La ROM se muestra por separado.' if shown else 'La ROM quedó agrupada con el port.')
        originals.trash(original, c.entries)
        c.save_prefs(hidden_originals=sorted({*c.prefs.get('hidden_originals', []), identifier}))
        return done('ROM enviada a la papelera.')


@tool('conflicts', 'app', FILES, 'Duplicados y conflictos', 'Juegos repetidos y emuladores instalados dos veces.')
class Conflicts:
    def form(c):
        from .conflicts import analyze
        found = analyze(c.entries, preferences=c.prefs)
        return {'fields': [rows([row(r['title'], r['note'], '\n'.join(r['paths'])) for r in found], 'No se encontraron duplicados ni conflictos.')]}


# --- Steam ------------------------------------------------------------------------------------------

@tool('steam-pending', 'app', STEAM, 'Cambios pendientes de Steam', 'Lo que se guarda cuando Steam se cierra.')
class SteamPending:
    def form(c):
        from .service import pending_changes
        waiting = pending_changes(c.store)
        return {'fields': [rows([row(r['name'], r['description'].split(':', 1)[0], r.get('detail', '')) for r in waiting], 'No hay cambios pendientes.')],
                'actions': [action('apply', 'Reiniciar Steam y aplicar', 'play', job=True, confirm='Steam se cierra y se vuelve a abrir. Cerrar antes los juegos abiertos.'),
                            action('cancel', 'Descartar los cambios', 'danger', confirm='Los accesos directos quedan como están ahora.')] if waiting else []}

    def run(c, name, progress, cancel):
        from . import service
        if name == 'cancel':
            return done('Cambios descartados.' if service.cancel_pending(c.store) else 'No había cambios pendientes.')
        progress('Aplicando los cambios en Steam…')
        service.restart_steam(c.store)
        return done('Cambios guardados en Steam.')


@tool('steam-many', 'app', STEAM, 'Agregar o quitar varios juegos', 'Marca los juegos que tienen que aparecer en Steam.')
class SteamMany:
    def form(c):
        games = [e for e in c.entries if not e.metadata.get('steam_store') and e.kind != 'steam']
        options = [{'id': e.id, 'label': e.name, 'note': e.platform, 'on': in_steam(e)} for e in sorted(games, key=lambda e: e.name.casefold())]
        return {'fields': [field('checks', 'games', 'Juegos', c.value('games', [o['id'] for o in options if o['on']]), options=options)] if options else [info('La biblioteca está vacía.')],
                'actions': [action('save', 'Guardar en Steam', 'play', confirm='Se agregan los juegos marcados y se quita el acceso directo de los que ya no lo están. Los juegos y las partidas no cambian.')] if options else []}

    def run(c, name, progress, cancel):
        from .runtime import diagnostics
        from .service import queue_entries, queue_removals
        wanted, found = set(c.value('games', [])), accounts()
        if not found:
            raise ValueError('Iniciar sesión en Steam para guardar los accesos directos.')
        adding, problems = [], []
        for entry in c.entries:
            if entry.id not in wanted or in_steam(entry) or entry.kind == 'steam' or entry.metadata.get('steam_store'):
                continue
            blocking = [i for i in diagnostics(entry, c.store)[0] if i.startswith(('No se encuentra', 'El programa no tiene', 'Un ejecutable Windows', 'Falta el entorno'))]
            problems.append(entry.name) if blocking else adding.append(entry)
        removing: dict[str, list] = {}
        for entry in c.entries:
            if in_steam(entry) and entry.kind != 'steam' and entry.id not in wanted:
                removing.setdefault(str(entry.metadata.get('steam_account') or found[0]), []).append(entry.metadata['steam_appid'])
        result = {'state': 'idle'}
        if adding:
            result = queue_entries(adding, found[0], c.store)
        for account, ids in removing.items():
            result = queue_removals(ids, pathlib.Path(account), c.store)
        text = f'{len(adding)} para agregar, {sum(map(len, removing.values()))} para quitar. ' + queued(result)
        return done(text + (' Faltan archivos de: ' + ', '.join(problems) + '.' if problems else ''))


@tool('steam-art', 'app', STEAM, 'Completar imágenes de Steam', 'Portada, fondo, logotipo e icono de todos los accesos directos.')
class SteamArt:
    def form(c):
        targets = [e for e in c.entries if in_steam(e) and e.metadata.get('steam_account')]
        if not c.prefs.get('steamgriddb_key'):
            return {'fields': [info('Hace falta una clave gratuita de SteamGridDB. Se guarda en Herramientas → Origen de las carátulas.', 'warn')]}
        if not targets:
            return {'fields': [info('Ningún juego de la biblioteca tiene acceso directo en Steam.')]}
        return {'fields': [info(f'Se buscan las imágenes que faltan en {len(targets)} accesos directos. Las que ya existen no se reemplazan.')],
                'actions': [action('complete', 'Buscar imágenes', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import steamart
        from .service import queue_art
        targets = [e for e in c.entries if in_steam(e) and e.metadata.get('steam_account')]
        items, report = steamart.complete_missing(c.prefs['steamgriddb_key'], targets, c.store, lambda text: (ports.check_cancel(cancel), progress('Buscando ' + text)))
        by_account: dict[str, list] = {}
        for item in items:
            by_account.setdefault(item.pop('account'), []).append(item)
        result = {'state': 'idle'}
        for account, found in by_account.items():
            result = queue_art(found, pathlib.Path(account), c.store)
        return done(f'{len(items)} imágenes nuevas. ' + queued(result) if items else 'No hay imágenes nuevas para agregar.')


# --- the app itself -----------------------------------------------------------------------------------

ROOTS = (('rom_roots', 'Bibliotecas de ROMs', 'La carpeta que contiene switch, wii, ps2…'), ('port_roots', 'Carpetas de ports', ''),
         ('quiver_roots', 'Instalaciones de Quiver', 'La carpeta que contiene Apps.'), ('prism_roots', 'Datos de Prism Launcher', 'La carpeta con prismlauncher.cfg.'),
         ('wiicompiled_roots', 'Datos de WiiCompiled', ''))


@tool('folders', 'app', APP, 'Carpetas y emuladores', 'Dónde buscar los juegos: microSD, discos y programas instalados en otro lugar.')
class Folders:
    def form(c):
        from .discovery import SYSTEMS, available_emulators
        from .installations import report
        deck = report(preferences=c.prefs)['emudeck']
        known, seen, chosen = available_emulators(preferences=c.prefs), set(), []
        for label, slug, _flags, _ext in SYSTEMS.values():
            if slug in seen:
                continue
            seen.add(slug)
            program = known.get(slug)
            chosen.append(pick_file('emulator:' + slug, label, ['*'], c.value('emulator:' + slug, ''), 'Encontrado: ' + ' '.join(program['command']) if program else 'No se encontró. Elegir el programa si está en otro lugar.'))
        return {'fields': [info('EmuDeck detectado en ' + deck['root'] if deck['installed'] else 'EmuDeck no está instalado. Elegir las carpetas a mano.')]
                + [field('paths', key, label, c.value(key, c.prefs.get(key, [])), hint) for key, label, hint in ROOTS]
                + [pick_folder('eden_config', 'Configuración de Eden', c.value('eden_config', c.prefs.get('eden_config', '')), 'Solo si no está en ~/.config/eden.'), heading('Emuladores')] + chosen,
                'actions': [action('save', 'Guardar y buscar juegos', 'play')]}

    def run(c, name, progress, cancel):
        changes = {}
        for key, _label, _hint in ROOTS:
            changes[key] = list(dict.fromkeys(str(pathlib.Path(p.strip()).expanduser()) for p in c.value(key, []) if str(p).strip()))
        emulators = dict(c.prefs.get('emulators', {}))
        for key, value in c.values.items():
            if key.startswith('emulator:') and value:
                emulators[key.split(':', 1)[1]] = [str(value)]
        c.save_prefs(**changes, emulators=emulators, eden_config=c.value('eden_config'))
        result = c.state.rescan_library()
        return done(f"Carpetas guardadas. {result['added']} juegos nuevos, {result['total']} en total.", close=True)


@tool('covers', 'app', APP, 'Origen de las carátulas', 'De dónde se descargan, y la clave de SteamGridDB.')
class Covers:
    def form(c):
        saved = bool(c.prefs.get('steamgriddb_key'))
        return {'fields': [choice('provider', 'Buscar en', [('automatic', 'Automático (recomendado)'), ('libretro', 'Libretro, consolas clásicas'), ('wikipedia', 'Wikipedia, sin cuenta'),
                                                            ('steamgriddb', 'SteamGridDB, con clave'), ('off', 'No descargar')], c.value('provider') or c.prefs.get('artwork_provider') or 'automatic'),
                           field('secret', 'key', 'Clave de SteamGridDB (opcional)', '', 'Hay una clave guardada. Escribir otra para cambiarla.' if saved else 'Sirve para las carátulas y las imágenes de Steam.'),
                           link('Conseguir la clave', 'https://www.steamgriddb.com/profile/preferences/api', 'Iniciar sesión con la cuenta de Steam y copiar la clave de la página de preferencias.')],
                'actions': [action('save', 'Guardar', 'play')] + ([action('forget', 'Quitar la clave', 'danger')] if saved else [])}

    def run(c, name, progress, cancel):
        if name == 'forget':
            c.save_prefs(steamgriddb_key='', artwork_provider='automatic' if c.prefs.get('artwork_provider') == 'steamgriddb' else c.prefs.get('artwork_provider', 'automatic'))
            return done('Clave quitada.')
        key = c.value('key') or c.prefs.get('steamgriddb_key', '')
        if c.value('provider') == 'steamgriddb' and not key:
            raise ValueError('Escribir la clave de SteamGridDB o elegir Automático, que no la necesita.')
        c.save_prefs(artwork_provider=c.value('provider') or 'automatic', steamgriddb_key=key)
        return done('Guardado.', close=True)


UPDATE_OPTIONS = (('check_updates', 'Buscar actualizaciones al abrir', True, ''), ('auto_update', 'Actualizar Deck Library sola', True, 'Se usa la próxima vez que se abre.'),
                  ('auto_update_ports', 'Actualizar los ports solos', False, 'Las partidas se conservan. No se actualiza un juego abierto.'),
                  ('catalog_auto', 'Mantener al día los ajustes recomendados', True, ''), ('community_ratings', 'Consultar los perfiles de la comunidad', True, ''))


@tool('update-options', 'app', APP, 'Actualizaciones automáticas', 'Elegir qué se actualiza solo.')
class UpdateOptions:
    def form(c):
        return {'fields': [field('switch', key, label, bool(c.value(key, c.prefs.get(key, default))), hint) for key, label, default, hint in UPDATE_OPTIONS], 'actions': [action('save', 'Guardar', 'play')]}

    def run(c, name, progress, cancel):
        c.save_prefs(**{key: bool(c.value(key, default)) for key, _label, default, _hint in UPDATE_OPTIONS})
        return done('Guardado.', close=True)


@tool('shortcuts', 'app', APP, 'Accesos a Deck Library', 'En el escritorio, en la barra de tareas y en Steam.')
class Shortcuts:
    def form(c):
        from . import app_shortcuts, library_app
        found = accounts()
        try:
            added = library_app.is_added(c.store, found, APP_DIR / 'app.py')
        except (OSError, ValueError):
            added = False
        pinned = app_shortcuts.is_pinned()
        fields = [field('switch', 'desktop', 'Icono en el escritorio', bool(c.value('desktop', app_shortcuts.has_desktop())))]
        if pinned or app_shortcuts.can_pin():
            fields.append(field('switch', 'pinned', 'Fijar en la barra de tareas', bool(c.value('pinned', pinned))))
        fields.append(info('Deck Library ya está en Steam: se puede abrir desde el Modo Juego.' if added else 'Agregarla a Steam permite abrirla desde el Modo Juego.' if found else 'Iniciar sesión en Steam para agregarla al Modo Juego.'))
        return {'fields': fields, 'actions': [action('save', 'Guardar', 'play')] + ([action('steam', 'Agregar a Steam')] if found and not added else [])}

    def run(c, name, progress, cancel):
        from . import app_shortcuts, library_app
        from .service import queue_art, queue_entries
        if name == 'steam':
            account, app = accounts()[0], APP_DIR / 'app.py'
            result = queue_entries([library_app.entry(app)], account, c.store)
            items = library_app.art_items(account, c.store, app)
            if items:
                queue_art(items, account, c.store, preserve_pending=True)
            return done(queued(result))
        app_shortcuts.set_desktop(bool(c.value('desktop', False)), APP_DIR)
        if 'pinned' in c.values:
            app_shortcuts.set_pinned(bool(c.value('pinned')), APP_DIR)
        return done('Accesos guardados.')


@tool('deck-max', 'app', APP, 'Ajustes máximos para la Deck', 'La mejor imagen que admite la pantalla, en los emuladores instalados.')
class DeckMax:
    def form(c):
        return {'fields': [info('Cambia la resolución interna y la calidad para la pantalla de 1280×800. Se guarda un respaldo de cada archivo. Los controles no se tocan. Algunos juegos exigentes pueden ir más lento.')],
                'actions': [action('apply', 'Aplicar', 'play', confirm='Se cambian los ajustes generales de los emuladores instalados.')]}

    def run(c, name, progress, cancel):
        from . import deckmax
        text = {'applied': 'listo', 'present': 'ya estaba así', 'busy': 'está abierto, cerrarlo y repetir', 'missing': 'no está instalado'}
        return done(' · '.join(f'{emulator}: {text.get(state, state)}' for emulator, state in deckmax.apply()))


@tool('catalog-refresh', 'app', APP, 'Actualizar la lista de ports', 'Trae los proyectos y las versiones publicadas desde la última vez.')
class CatalogRefresh:
    def form(c):
        return {'fields': [info(f'{len(c.state.catalog_cache)} ports en la lista.')], 'actions': [action('refresh', 'Actualizar la lista', 'play', job=True)]}

    def run(c, name, progress, cancel):
        progress('Descargando la lista de ports…')
        before = len(c.state.catalog_cache)
        ports.catalog(c.store, force=True, extra=c.prefs.get('catalog_sources', []))
        c.state.reload_catalog()
        return done(f'{len(c.state.catalog_cache)} ports en la lista, {max(0, len(c.state.catalog_cache) - before)} nuevos.')


# --- updates that do not come from the catalogue ----------------------------------------------------------

def _app_update(c):
    from . import updates
    return updates.cached(c.store).get('app')


@tool('app-update', 'app', APP, 'Actualizar Deck Library', 'Descarga la versión nueva, la comprueba y la instala.', when=_app_update)
class AppUpdate:
    def form(c):
        value = _app_update(c)
        if not value:
            return {'fields': [info('Deck Library está al día.', 'good')]}
        return {'fields': [info('Versión nueva: ' + value['version'] + '. La biblioteca y los ajustes se conservan.')], 'actions': [action('update', 'Actualizar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import updates
        version = updates.install_update(_app_update(c), c.store, progress)
        return done(f'Versión {version} instalada. Cerrar y volver a abrir Deck Library.')



class EdenVersion:
    """The same page from Tools and from a Switch game."""
    def form(c):
        from . import eden_versions
        value = eden_versions.overview(c.store, c.entries, c.eden)
        listed = []
        for v in value['versions']:
            title = {'nightly': 'Versión de prueba', 'stable': 'Eden ' + v['name'].lstrip('v')}.get(v['kind'], 'La versión que estaba instalada')
            note = ' · '.join(x for x in ('/'.join(reversed(v['date'].split('-'))), v['name'] if v['kind'] == 'nightly' else '') if x)
            actions = [] if v['active'] else [action('use:' + v['id'], 'Usar esta' if v['kept'] else 'Descargar y usar', 'play', job=True)]
            if v['kept'] and not v['active']:
                actions.append(action('remove:' + v['id'], 'Borrar', confirm='Se borra esta copia de Eden. Los juegos y las partidas no se tocan.'))
            listed.append(row(title, note, 'En uso' if v['active'] else 'Guardada' if v['kept'] else '', actions, True if v['active'] else None))
        known = eden_versions.advice(c.entry, next(v['name'] for v in value['versions'] if v['active']))
        return {'fields': ([info(known, 'warn')] if known else [])
                + [info('La versión anterior queda guardada para poder volver. Antes de cada cambio se respaldan los ajustes y las partidas. La versión de prueba trae los últimos arreglos y puede tener errores nuevos.')]
                + ([info('No se pudo consultar a Eden. Se muestran solo las versiones guardadas.', 'warn')] if value['offline'] else []) + [rows(listed)]}

    def run(c, name, progress, cancel):
        from . import eden_versions
        verb, _, ident = name.partition(':')
        if verb == 'remove':
            eden_versions.remove(c.store, ident, c.entries, c.eden)
            return done('Versión borrada.')
        if verb != 'use':
            raise ValueError('Acción no válida.')
        report = percent(progress, 'Descargando')
        eden_versions.use(c.store, ident, c.entries, c.eden, progress, cancel, lambda ready, total: report({'done': ready, 'total': total}))
        return done('Versión de Eden cambiada.')


def _eden(c):
    from . import eden_versions
    return eden_versions.active(c.entries) is not None


tool('eden-version', 'app', APP, 'Versión de Eden', 'Elegir con qué versión se abren los juegos de Switch.', when=_eden)(EdenVersion)


def _wii(c):
    from . import wiiupdate
    return wiiupdate.installations(c.prefs)


@tool('wii-update', 'app', APP, 'Actualizar Mario Kart Wii', 'Descarga la versión oficial nueva y vuelve a compilar el juego.', when=_wii)
class WiiUpdate:
    def form(c):
        from . import wiiupdate
        return {'fields': [info('Necesita unos 20 GB libres y tarda varios minutos. Cerrar el juego antes. Si algo falla, vuelve la versión anterior.'),
                           pick_file('image', 'Imagen limpia de Mario Kart Wii europeo (RMCP01)', ['iso', 'rvz', 'wbfs', 'gcz'], c.value('image') or str(wiiupdate.find_image(c.entries) or ''))],
                'actions': [action('update', 'Actualizar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import wiiupdate
        image, latest = c.path('image', 'Elegir la imagen de Mario Kart Wii.'), wiiupdate.latest()
        if not latest:
            raise ValueError('No se pudo consultar la última versión.')
        report = percent(progress, 'Descargando')
        tag = wiiupdate.update(_wii(c)[0], latest, str(image), progress, cancel=cancel, transfer=report)
        c.state.check_updates_now()
        return done('Mario Kart Wii actualizado a ' + str(tag) + '.')


def _p2099(c):
    return next((e for e in c.entries if e.metadata.get('adapter') == 'project2099'), None)


@tool('project2099-update', 'app', APP, 'Actualizar Spider-Man: Edge of Time', 'Con respaldo completo; las partidas se conservan.', when=_p2099)
class Project2099Update:
    def form(c):
        from . import project2099_update
        return {'fields': [info('Se conserva una copia completa de la versión anterior. Si cambia el motor, los mods y ajustes anteriores quedan en esa copia.'),
                           pick_file('source', 'Copia de Xbox 360 (ISO, ZIP o 7z)', ['iso', 'zip', '7z'], c.value('source') or str(project2099_update.source_for(_p2099(c), c.entries) or ''))],
                'actions': [action('update', 'Actualizar', 'play', job=True)]}

    def run(c, name, progress, cancel):
        from . import project2099_update, updates
        from .models import atomic_json
        source = c.path('source', 'Elegir la copia de Xbox 360.')
        result = project2099_update.update(_p2099(c), str(source), ports.release_for(updates.PROJECT2099_REPO), c.store, percent(progress, 'Descargando'), cancel)
        cached = updates.cached(c.store)
        cached['project2099'] = None
        atomic_json(updates.cache_path(c.store), cached)
        c.state._load_cached_updates()
        return done('Actualizado a ' + str(result['version']) + '.')


# --- help ------------------------------------------------------------------------------------------------

GUIDE = (('Encontrar juegos', 'Mis juegos muestra lo que hay en la Deck. Si falta algo, Buscar juegos nuevos vuelve a revisar las carpetas.'),
         ('Instalar un port', 'Conseguir ports → elegir un juego → Instalar. Si hace falta el juego original, la misma página lo pide.'),
         ('Ajustar un juego', 'En la ficha del juego se elige un perfil. Los ajustes anteriores se pueden restaurar.'),
         ('Jugar desde Steam', 'Agregar a Steam crea el acceso con su carátula. Aparece cuando Steam se cierra y se vuelve a abrir.'),
         ('Pedir algo o avisar de un problema', 'En Solicitudes. Con una cuenta, la respuesta llega a la misma sección.'),
         ('Usar el mando', 'A elige, B vuelve, X busca, Y marca un favorito, L1 y R1 cambian de sección y SELECT pliega el menú.'))


@tool('guide', 'app', HELP, 'Cómo se usa', 'Lo básico en un minuto.')
class Guide:
    def form(c):
        return {'fields': [part for title, text in GUIDE for part in (heading(title), info(text))]}


@tool('verified', 'app', HELP, 'Juegos comprobados', 'Probados en una Steam Deck, con el arreglo que necesitó cada uno.')
class Verified:
    def form(c):
        from . import validated_games
        listed = []
        for game in validated_games.catalog():
            installed = validated_games.matching(game, c.entries)
            links = [action('game:' + installed.id, 'Abrir en mi biblioteca')] if installed else [action('port:' + game['repository'], 'Ver el port')] if game['repository'] else []
            listed.append(row(game['name'], game['program'] + ' · ' + game['version'], '\n'.join((game['fix'], game['result'], game['limitations'])), links, True if installed else None))
        return {'fields': [info('Revisar la versión y las limitaciones antes de instalar. No es una certificación de Valve.'), rows(listed)]}

    def run(c, name, progress, cancel):
        kind, target = name.split(':', 1)
        return done('', close=True, **{'open_game' if kind == 'game' else 'open_port': target})


def _launch_error(c):
    try:
        value = json.loads((c.store.root / 'last-launch-error.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) and isinstance(value.get('message'), str) else None


@tool('last-error', 'app', HELP, 'Último error de un juego', 'Qué pasó la última vez que un juego no abrió.', when=_launch_error)
class LastError:
    def form(c):
        value = _launch_error(c) or {'message': 'No hay errores guardados.'}
        entry = next((e for e in c.entries if e.id == value.get('entry_id')), None)
        return {'fields': [raw(value['message'])], 'actions': [action('game:' + entry.id, 'Abrir el juego')] if entry else []}

    def run(c, name, progress, cancel):
        return done('', close=True, open_game=name.split(':', 1)[1])

