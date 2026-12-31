"""The PS5 section: games, BIOS files, Switch keys and firmware from this Deck to a console on the same network, and new versions of what it has installed."""
from __future__ import annotations

import ftplib
import urllib.error

from . import ports, ps5_catalog, ps5_ftp, ps5_saves, ps5_send, ps5_sites, ps5_updates
from .ps5_rules import CONSOLES
from .i18n import translate
from .ui_tools import action, choice, done, field, heading, info, link, open_program, pick_file, row, rows, tool

GROUP = 'PS5'
KEYS_NOTICE = 'Si ProsperoEden está abierto en la PS5, cerrarlo y volver a abrirlo.'


def amount(size):
    return f'{size / 10 ** 9:.1f} GB' if size >= 10 ** 9 else f'{max(size / 10 ** 6, .1):.1f} MB'


def found(c):
    """The last search. It is kept while the app is open, and marks what was sent since."""
    return getattr(c.state, 'ps5_found', None)


def icons(c):
    return c.store.root / 'ps5-icons'


def covers(c):
    """{file of a game: its cover in this library}"""
    return {word: entry.cover for entry in c.entries if entry.cover for word in entry.command if '/' in word}


def start(c):
    """The connection, the same in both pages: the address to look for, or the console already found."""
    result = found(c)
    if result:
        return [rows([row(f'PS5 conectada: {result["address"]}', '', '', [action('search', 'Buscar otra vez'), action('other', 'Usar otra PS5')], ok=True)])], []
    return ([field('text', 'address', 'Dirección de la PS5', c.value('address') or c.prefs.get('ps5_address', ''), 'Vacía para buscarla en la red. En la PS5 tiene que estar activo el servidor FTP.')],
            [action('search', 'Buscar', 'play')])


def connect(c, name):
    if name == 'other':
        c.state.ps5_found = c.state.ps5_updates = c.state.ps5_catalog = c.state.ps5_saves = None
        return done('')
    text = (found(c) or {}).get('address') or c.value('address') or ps5_ftp.find()
    if not text:
        raise ValueError('No se encontró una PS5 en la red. Revisar que esté encendida y con el servidor FTP activo, o escribir su dirección.')
    target = ps5_ftp.address(text)
    try:
        result = ps5_send.search(target, ps5_send.local_files(c.store))
    except (OSError, EOFError, ftplib.Error):
        raise ValueError('Se cortó la conexión con la PS5. Probar otra vez.') from None
    ps5_catalog.app_icons(target, [row['app'] for row in (*result['emulators'], *result['ports'])], icons(c))
    c.state.ps5_found = {**result, 'target': target, 'address': text}
    c.save_prefs(ps5_address=text)
    return done(f'PS5 conectada: {text}')


def send(c, items, progress, cancel, notice=''):
    result = found(c)
    if not result or not items:
        raise ValueError('Marcar primero qué pasar a la PS5.')
    outcome = ps5_send.send(result['target'], items, progress, cancel)
    sent, failed = len(outcome['sent']), outcome['failed']
    problems = '\n'.join(f'{item.name} · {reason}' for item, reason in failed[:3])
    if outcome['cancelled']:
        return done(f'Envío cancelado. Llegaron completos: {sent} de {len(items)}.')
    if not sent:
        raise ValueError(problems)
    text = f'Copiados a la PS5: {sent} de {len(items)}'
    return done('\n'.join(part for part in (text, problems, outcome['stopped'], notice) if part))


@tool('ps5-games', 'ps5', GROUP, 'Pasar juegos a la PS5', 'Se copian por la red a los emuladores y ports que la PS5 ya tiene instalados. No se reemplaza nada.')
class Ps5Games:
    def form(c):
        fields, actions = start(c)
        result = found(c)
        if not result:
            return {'fields': fields, 'actions': actions}
        emulators, ports = result['emulators'], result['ports']
        options = [(str(i), f'{CONSOLES[e["system"]]} · {e["name"]} ({sum(not g.there for g in e["games"])})') for i, e in sorted(enumerate(emulators), key=lambda pair: all(g.there for g in pair[1]['games']))]
        if ports:
            options.append(('ports', f'Ports que necesitan su juego ({len(ports)})'))
        if result['suggested']:
            options.append(('missing', 'Consolas sin emulador en la PS5'))
        if options:
            ready = next((str(i) for i, e in enumerate(emulators) if any(not g.there for g in e['games'])), options[0][0])
            chosen = c.value('console') or getattr(c.state, 'ps5_console', '')
            chosen = chosen if chosen in dict(options) else ready
            c.state.ps5_console = chosen
            pills = choice('console', 'Dónde se van a jugar', options, chosen, refresh=True)
            for option in pills['options']:
                if option['id'].isdigit():
                    option['icon'] = ps5_catalog.saved_icon(icons(c), emulators[int(option['id'])]['app'])
            fields.append({**pills, 'type': 'pills'})
            if chosen == 'missing':
                fields += [link(name, f'https://github.com/{repository}/releases', ' · '.join(f'{label}: {count}' for label, count in consoles)) for name, repository, consoles in result['suggested']]
            elif chosen == 'ports':
                fields += [rows([row(p['name'], 'Necesita {}.'.format(p['needs']), ' · '.join(filter(None, (p['note'], *(f'{name} · {reason}' for name, reason in p['rejected'][:3]), '' if p['options'] or p['rejected'] else 'No está en la Deck.'))),
                                     [action(f'port:{i}:{j}', f'Pasar {o.name} ({amount(o.size)})', job=True, confirm=o.detail) for j, o in enumerate(p['options']) if not o.there],
                                     ok=True if any(o.there for o in p['options']) else None, icon=ps5_catalog.saved_icon(icons(c), p['app'])) for i, p in enumerate(ports)])]
            else:
                fields += Ps5Games.games(c, emulators[int(chosen)], chosen)
                if any(not g.there for g in emulators[int(chosen)]['games']) and not emulators[int(chosen)]['blocked']:
                    actions.insert(0, action('send', 'Pasar los marcados', 'play', job=True))
        else:
            fields.append(info('La PS5 no tiene instalado ningún emulador ni port de la lista.'))
        return {'fields': fields, 'actions': actions}

    def games(c, emulator, index):
        """The games one emulator can play, without the ones it already has."""
        blocked = emulator['blocked']
        if blocked:
            return [info(f'ProsperoEden usa la carpeta {blocked}, que está en otro disco. Solo se copia al almacenamiento interno de la PS5.', 'warn')]
        art = covers(c)
        waiting = [{'id': str(i), 'label': g.name, 'icon': next((art[str(file.path)] for file in g.files if str(file.path) in art), ''), 'note': ' · '.join(filter(None, (amount(g.size), g.detail)))} for i, g in enumerate(emulator['games']) if not g.there]
        there = len(emulator['games']) - len(waiting)
        fields = [info(emulator['note'])] if emulator['note'] else []
        if there:
            fields.append(info(f'Ya están en la PS5: {there}.'))
        if waiting:
            key = f'games-{index}'
            fields.append(field('checks', key, 'Juegos', c.value(key, []), options=waiting))
        elif not there:
            fields.append(info('No hay juegos de esta consola en la Deck, o están en un formato que este emulador no abre.'))
        return fields

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        result = found(c)
        if not result:
            raise ValueError('Buscar primero la PS5.')
        try:
            if name.startswith('port:'):
                _, port, option = name.split(':')
                items = [result['ports'][int(port)]['options'][int(option)]]
            else:
                index = c.value('console')
                games = result['emulators'][int(index)]['games']
                items = [games[int(i)] for i in c.value(f'games-{index}', [])]
        except (ValueError, IndexError):
            raise ValueError('La lista cambió. Buscar otra vez.') from None
        return send(c, [item for item in items if not item.there], progress, cancel)


@tool('ps5-files', 'ps5', GROUP, 'BIOS, claves y firmware para la PS5', 'Los archivos propios que piden los emuladores de la PS5 y que todavía no tienen.')
class Ps5Files:
    LABELS = {'switchkeys': 'Claves de Switch', 'switchfw': 'Firmware de Switch'}

    def form(c):
        fields, actions = start(c)
        result = found(c)
        if not result:
            return {'fields': fields, 'actions': actions}
        needs = [(i, need) for i, need in enumerate(result['needs']) if not (need['item'] and need['item'].there)]
        items = []
        for i, need in needs:
            title = Ps5Files.LABELS.get(need['kind']) or 'BIOS · ' + CONSOLES[need['system']]
            item = need['item']
            detail = ' · '.join(filter(None, (*need.get('regions', []), f'Archivos: {len(item.files)}', amount(item.size)))) if item else 'No se encontraron en la Deck.'
            items.append(row(title, need['name'], detail, [action(f'need:{i}', 'Pasar', 'play', job=True)] if item else [], icon=ps5_catalog.saved_icon(icons(c), need['app'])))
        fields.append(rows(items, 'Los emuladores de la PS5 no necesitan ningún archivo más.'))
        kinds = {need['kind'] for _, need in needs}
        if 'switchkeys' in kinds:
            fields.append(pick_file('keys', 'Elegir otro prod.keys', ['keys'], c.value('keys'), 'Si al lado está title.keys, también se copia.'))
        if 'switchfw' in kinds:
            fields.append(pick_file('firmware', 'Elegir otro firmware', ['zip', 'nca'], c.value('firmware'), 'El .zip, o cualquiera de los .nca de su carpeta.'))
        if kinds & {'switchkeys', 'switchfw'}:
            actions.insert(0, action('picked', 'Pasar los archivos elegidos', job=True))
        return {'fields': fields, 'actions': actions}

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        result = found(c)
        if not result:
            raise ValueError('Buscar primero la PS5.')
        if name == 'picked':
            items = []
            for kind, key, read in (('switchkeys', 'keys', ps5_send.picked_keys), ('switchfw', 'firmware', ps5_send.picked_firmware)):
                need = next((need for need in result['needs'] if need['kind'] == kind and not (need['item'] and need['item'].there)), None)
                if need and c.value(key):
                    files = read(c.path(key, 'Elegir el archivo.'))
                    need['item'] = ps5_send.Item(need['app'], Ps5Files.LABELS[kind], files, need['folder'], [file.name for file in files])
                    items.append(need['item'])
            return send(c, items, progress, cancel, KEYS_NOTICE)
        try:
            need = result['needs'][int(name.split(':')[1])]
        except (ValueError, IndexError):
            raise ValueError('La lista cambió. Buscar otra vez.') from None
        return send(c, [need['item']] if need['item'] else [], progress, cancel, KEYS_NOTICE if need['kind'] != 'bios' else '')


@tool('ps5-updates', 'ps5', GROUP, 'Actualizar homebrews y archivos .elf de la PS5', 'Versiones nuevas de los homebrews y archivos .elf que la PS5 ya tiene instalados. Las partidas y los ajustes no se tocan.')
class Ps5Updates:
    KEEPS = 'La versión anterior queda guardada para poder volver.'

    def form(c):
        fields, actions = start(c)
        result = found(c)
        if not result:
            return {'fields': fields, 'actions': actions}
        checked = getattr(c.state, 'ps5_updates', None)
        if not checked or checked['target'] != result['target']:
            return {'fields': fields, 'actions': [action('check', 'Buscar actualizaciones', 'play', job=True)]}
        apps, elves = checked['apps'], checked['payloads']
        new = [(f'app:{i}', app, f'Se descarga de github.com/{app.repo}.') for i, app in enumerate(apps) if app.state == 'update']
        new += [(f'elf:{i}', item, Ps5Updates.origin(item)) for i, item in enumerate(elves) if item.state == 'update']
        changes = lambda ident, item: [action('notes:' + ident, 'Ver cambios')] if item.notes else []
        fields.append(rows([row(item.name, f'{item.version} → {item.latest}' if item.version and item.latest else item.latest and f'Versión publicada: {item.latest}', Ps5Updates.excerpt(item) or origin,
                                [action(ident, 'Actualizar', 'play', job=True, confirm=f'{origin}\n{Ps5Updates.KEEPS}'), *changes(ident, item)], icon=item.icon) for ident, item, origin in new], 'No hay actualizaciones.'))
        unsure = [row(app.name, f'Instalada: {app.version} · Publicada: {app.latest}', 'Los números no se pueden comparar. Revisar si hace falta.',
                      [action(f'app:{i}', 'Instalar la publicada', job=True, confirm=f'Se descarga de github.com/{app.repo}.\n{Ps5Updates.KEEPS}'), *changes(f'app:{i}', app)], icon=app.icon) for i, app in enumerate(apps) if app.state == 'unknown']
        if unsure:
            fields += [heading('Sin confirmar'), rows(unsure)]
        if checked['previous']:
            fields += [heading('Volver a la versión anterior'), rows([row(name, '', '', [action('back:' + key, 'Volver', job=True, confirm='Se quita la última actualización. Las partidas y los ajustes no se tocan.')]) for key, name in checked['previous']])]
        for text, items in (('Al día', [item for item in (*apps, *elves) if item.state == 'current']),
                            ('Dependen del firmware y se actualizan a mano', [item for item in elves if item.origin == 'manual']),
                            ('Sin un origen conocido', [item for item in apps if item.state == 'none'] + [item for item in elves if item.state == 'none' and item.origin != 'manual']),
                            ('No se pudieron consultar', [item for item in (*apps, *elves) if item.state == 'failed'])):
            if items:
                fields += [heading(text), rows([row(item.name, item.version, item.file if isinstance(item, ps5_updates.Payload) else '', icon=item.icon) for item in items])]
        actions = [action('check', 'Buscar otra vez las actualizaciones', job=True)]
        if len(new) > 1:
            actions.insert(0, action('all', f'Actualizar todo ({len(new)})', 'play', job=True, confirm=f'Se actualizan uno por uno.\n{Ps5Updates.KEEPS}'))
        return {'fields': fields, 'actions': actions}

    def check(c, target, progress, cancel):
        checked = ps5_updates.check(target, progress, cancel)
        progress('Buscando los íconos')
        found = ps5_catalog.app_icons(target, [app.id for app in checked['apps']], icons(c))
        try:
            pictures = ps5_catalog.payload_icons(icons(c))[0]
        except (OSError, ValueError):
            pictures = {}
        for app in checked['apps']:
            app.icon = found.get(app.id, '')
        for item in checked['payloads']:
            project = ps5_updates.ELF_PROJECTS.get(item.file.lower(), ('',))[0]
            item.icon = ps5_catalog.icon_of(item, pictures) or next((app.icon for app in checked['apps'] if project and app.repo == project), '')
        return checked

    def excerpt(item):
        text = ' '.join(item.notes.split())
        return text if len(text) <= 180 else text[:180].rsplit(' ', 1)[0] + '…'

    def origin(item):
        if item.origin == 'app':
            return 'Es el que trae ahora su homebrew.'
        return 'Se descarga de la lista del gestor de payloads.' if item.origin == 'list' else f'Se descarga de github.com/{ps5_updates.ELF_PROJECTS[item.file.lower()][0]}.'

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        result = found(c)
        if not result:
            raise ValueError('Buscar primero la PS5.')
        target = result['target']
        try:
            if name == 'check':
                c.state.ps5_updates = {**Ps5Updates.check(c, target, progress, cancel), 'target': target}
                return done('Búsqueda terminada.')
            checked = c.state.ps5_updates
            if name.startswith('notes:'):
                _, kind, index = name.split(':')
                item = checked['apps' if kind == 'app' else 'payloads'][int(index)]
                return done('', notes={'title': f'{item.name} {item.latest}'.strip(), 'text': item.notes})
            if name.startswith('back:'):
                key = name[5:]
                app = next((app for app in checked['apps'] if app.id == key), None)
                elf = next((item for item in checked['payloads'] if 'elf/' + ps5_updates._key(item) == key), None)
                if not app and not elf:
                    raise ValueError('La lista cambió. Buscar otra vez.')
                progress(f'Aplicando la versión anterior de {(app or elf).name}')
                ps5_updates.restore(target, key[4:], app, elf.folder if elf else '')
                c.state.ps5_updates = {**Ps5Updates.check(c, target, progress, cancel), 'target': target}
                return done(f'Versión anterior restaurada: {(app or elf).name}')
            if name == 'all':
                chosen = [item for item in (*checked['apps'], *checked['payloads']) if item.state == 'update']
            else:
                kind, index = name.split(':')
                chosen = [checked['apps' if kind == 'app' else 'payloads'][int(index)]]
        except (TypeError, IndexError, AttributeError):
            raise ValueError('La lista cambió. Buscar otra vez.') from None
        except (OSError, EOFError, ftplib.Error) as error:
            raise ValueError(ps5_updates._reason(error)) from None
        work, ready, problems, cancelled = c.store.root / 'ps5-updates', [], [], False
        for item in chosen:
            try:
                if isinstance(item, ps5_updates.App):
                    ps5_updates.update_app(target, item, work, progress, cancel)
                    key = item.id
                else:
                    ps5_updates.update_payload(target, item, work, progress, cancel)
                    key = 'elf/' + ps5_updates._key(item)
                ready.append(item)
                if (key, item.name) not in checked['previous']:
                    checked['previous'].append((key, item.name))
            except ports.Cancelled:
                cancelled = True
                break
            except (OSError, EOFError, ValueError, ftplib.Error) as error:
                problems.append(f'{item.name} · {ps5_updates._reason(error)}')
        if cancelled:
            return done(f'Actualización cancelada. Quedaron actualizados: {len(ready)} de {len(chosen)}.')
        if not ready:
            raise ValueError('\n'.join(problems[:3]))
        elf = 'Un .elf actualizado se usa la próxima vez que se carga.' if any(not isinstance(item, ps5_updates.App) for item in ready) else ''
        return done('\n'.join(filter(None, (f'Actualizados: {len(ready)} de {len(chosen)}', *problems[:3], elf))))


@tool('ps5-catalog', 'ps5', GROUP, 'Instalar homebrews y archivos .elf en la PS5', 'Se descargan de sus proyectos, se comprueban y se copian a la PS5. No se reemplaza nada.')
class Ps5Catalog:
    KINDS = (('consoles', 'Ports de consolas'), ('pc', 'Ports de PC'), ('emulators', 'Emuladores'), ('games', 'Juegos homebrew'), ('media', 'Video y música'), ('tools', 'Utilidades'), ('elf', 'Archivos .elf'))

    def form(c):
        fields, actions = start(c)
        result, listed = found(c), getattr(c.state, 'ps5_catalog', None)
        if not result:
            return {'fields': fields, 'actions': actions}
        if not listed or listed['target'] != result['target']:
            return {'fields': fields + [info('La lista de homebrews es la de prosperostore.net y la de archivos .elf es la de Payload Manager.')], 'actions': [action('list', 'Ver qué hay para instalar', 'play', job=True)]}
        offers = listed['offers']
        options = [(kind, f'{translate(label)} ({sum(offer.kind == kind and not offer.there for offer in offers)})') for kind, label in Ps5Catalog.KINDS if any(offer.kind == kind for offer in offers)]
        chosen = c.value('kind') or getattr(c.state, 'ps5_kind', '')
        c.state.ps5_kind = chosen = chosen if chosen in dict(options) else options[0][0] if options else ''
        if options:
            fields.append({**choice('kind', 'Qué instalar', options, chosen, refresh=True), 'type': 'pills'})
        blocked = chosen == 'elf' and not listed['manager']
        if blocked:
            fields.append(info('La PS5 no tiene Payload Manager, que es el que carga estos archivos.', 'warn'))
        shown = sorted(((i, offer) for i, offer in enumerate(offers) if offer.kind == chosen), key=lambda pair: bool(pair[1].there))
        fields.append(rows([row(offer.name, f'En la PS5: {offer.there}' if offer.there else ' · '.join(filter(None, (offer.version, amount(offer.size) if offer.size else '', offer.author))), offer.note,
                                [] if offer.there or blocked else [action(f'get:{i}:{offer.id}', 'Instalar', 'play', job=True, confirm=Ps5Catalog.ask(offer))],
                                ok=True if offer.there else None, icon=offer.icon) for i, offer in shown], 'No hay nada para instalar.'))
        if chosen == 'elf' and listed['manual']:
            fields.append(info(f'Dependen del firmware y se instalan desde Payload Manager: {", ".join(listed["manual"])}'))
        return {'fields': fields, 'actions': [action('list', 'Buscar otra vez', job=True)]}

    def ask(offer):
        if offer.kind == 'elf':
            return '\n'.join((offer.name, 'Queda en Payload Manager, sin cargarse solo al encender la PS5.'))
        return '\n'.join((offer.name, 'Se instala en el almacenamiento interno de la PS5.'))

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        result = found(c)
        if not result:
            raise ValueError('Buscar primero la PS5.')
        target = result['target']
        try:
            if name == 'list':
                c.state.ps5_catalog = {**ps5_catalog.load(target, icons(c), progress, cancel), 'target': target}
                return done('Lista actualizada.')
            _, index, ident = name.split(':')
            offer = c.state.ps5_catalog['offers'][int(index)]
            if offer.id != ident or offer.there:
                raise IndexError
        except (TypeError, IndexError, AttributeError):
            raise ValueError('La lista cambió. Buscar otra vez.') from None
        except (OSError, EOFError, ftplib.Error) as error:
            raise ValueError(Ps5Catalog.reason(error)) from None
        try:
            ps5_catalog.install(target, offer, c.store.root / 'ps5-updates', progress, cancel)
        except (OSError, EOFError, ftplib.Error) as error:
            raise ValueError(Ps5Catalog.reason(error)) from None
        for other in c.state.ps5_catalog['offers']:
            if other is offer or offer.title and other.title == offer.title:
                other.there = offer.name
        c.state.ps5_updates = None
        if offer.kind == 'elf':
            return done('\n'.join((f'Instalado en la PS5: {offer.name}', 'Se carga desde Payload Manager.')))
        try:
            connect(c, 'search')  # a new emulator can already take games
        except ValueError:
            pass
        return done('\n'.join((f'Instalado en la PS5: {offer.name}', 'Aparece en el inicio de la PS5 en unos segundos.')))

    def reason(error):
        return 'No se pudo consultar internet. Probar otra vez.' if isinstance(error, urllib.error.URLError) else ps5_updates._reason(error)


@tool('ps5-saves', 'ps5', GROUP, 'Copiar las partidas de la PS5', 'Las copias se guardan en esta Deck, separadas por usuario. En la PS5 no se cambia nada.')
class Ps5Saves:
    SEALED = 'La PS5 guarda cifradas las partidas de sus juegos: la copia sirve solo para la misma consola y el mismo usuario. Deck Library todavía no las devuelve a la PS5.'

    def root(c):
        return c.store.root / 'ps5-saves'

    def pictures(c, ident, user):
        return ps5_catalog.saved_icon(c.store.root / 'ps5-save-icons' if user else icons(c), ident)

    def shown(c, listed):
        """The user on the screen: (id, name, games). An empty id is the homebrew apps, the same for every user."""
        chosen = c.value('user') or getattr(c.state, 'ps5_user', '')
        user = next((user for user in listed['users'] if (user[0] or 'homebrew') == chosen), listed['users'][0])
        c.state.ps5_user = user[0] or 'homebrew'
        return user

    def form(c):
        fields, actions = start(c)
        result, listed = found(c), getattr(c.state, 'ps5_saves', None)
        if not result:
            return {'fields': fields, 'actions': actions}
        if not listed or listed['target'] != result['target']:
            return {'fields': fields, 'actions': [action('look', 'Buscar partidas', 'play', job=True)]}
        again = action('look', 'Buscar otra vez las partidas', job=True)
        if not listed['users']:
            return {'fields': fields + [info('No se encontraron partidas en la PS5.')], 'actions': [again]}
        user, _, games = Ps5Saves.shown(c, listed)
        fields.append({**choice('user', 'Usuario', [(ident or 'homebrew', f'{name or "Homebrews"} ({len(own)})') for ident, name, own in listed['users']], user or 'homebrew', refresh=True), 'type': 'pills'})
        fields.append(info(Ps5Saves.SEALED if user else 'Los homebrews usan las mismas partidas para todos los usuarios de la PS5.'))
        root = Ps5Saves.root(c)
        states = {game.key: ps5_saves.state(root, game) for game in games}
        waiting = [game for game in games if states[game.key] != 'current']
        if waiting:
            fields.append(field('checks', f'saves-{user or "homebrew"}', 'Partidas para copiar', c.value(f'saves-{user or "homebrew"}', []), options=[
                {'id': game.key, 'label': game.name, 'icon': Ps5Saves.pictures(c, game.ident, user),
                 'note': ' · '.join(filter(None, (game.platform if user else '', amount(game.size), game.date[:10], translate('Cambió desde la última copia') if states[game.key] == 'changed' else '')))} for game in waiting]))
        kept = [(game, copies) for game in games for copies in [ps5_saves.copies(root, game)] if copies]
        if kept:
            fields += [heading('Copias guardadas'), rows([row(game.name, f'Copias: {len(copies)} · Última: {copies[0][1]["created"][:10]}', 'Copia al día' if states[game.key] == 'current' else 'Cambió desde la última copia',
                                                              [action('open:' + game.key, 'Abrir carpeta')], ok=states[game.key] == 'current' or None, icon=Ps5Saves.pictures(c, game.ident, user)) for game, copies in kept])]
        actions = [again]
        if waiting:
            size = amount(sum(game.size for game in waiting))
            actions = [action('picked', 'Copiar las marcadas', 'play', job=True), action('all', f'Copiar todas ({len(waiting)} · {size})', job=True, confirm=f'Ocupan hasta {size} en esta Deck. Cerrar antes los juegos en la PS5.'), again]
        return {'fields': fields, 'actions': actions}

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        result = found(c)
        if not result:
            raise ValueError('Buscar primero la PS5.')
        target, root = result['target'], Ps5Saves.root(c)
        if name == 'look':
            try:
                users = ps5_saves.look(target, progress, cancel)
            except (OSError, EOFError, ftplib.Error) as error:
                raise ValueError(ps5_updates._reason(error)) from None
            progress('Buscando los íconos')
            ps5_saves.icons(target, [game for user in users for game in user[2]], c.store.root / 'ps5-save-icons')
            ps5_catalog.app_icons(target, [game.ident for user in users if not user[0] for game in user[2]], icons(c))
            c.state.ps5_saves = {'target': target, 'users': users}
            return done('Lista actualizada.')
        listed = getattr(c.state, 'ps5_saves', None)
        if not listed or listed['target'] != target or not listed['users']:
            raise ValueError('La lista cambió. Buscar otra vez.')
        user, _, games = Ps5Saves.shown(c, listed)
        if name.startswith('open:'):
            game = next((game for game in games if game.key == name[5:]), None)
            if not game or not (root / game.key).is_dir():
                raise ValueError('La lista cambió. Buscar otra vez.')
            open_program(['xdg-open', str(root / game.key)])
            return done('')
        marked = c.value(f'saves-{user or "homebrew"}', [])
        chosen = [game for game in games if (name == 'all' or game.key in marked) and ps5_saves.state(root, game) != 'current']
        if not chosen:
            raise ValueError('Marcar primero qué partidas copiar.')
        new, same, problems, cancelled = 0, 0, [], False
        for index, game in enumerate(chosen):
            try:
                if ps5_saves.backup(target, root, game, (lambda text, index=index: progress(f'{index + 1}/{len(chosen)} · {text}')) if len(chosen) > 1 else progress, cancel):
                    new += 1
                else:
                    same += 1
            except ports.Cancelled:
                cancelled = True
                break
            except (OSError, EOFError, ValueError, ftplib.Error) as error:
                problems.append(f'{game.name} · {ps5_updates._reason(error)}')
                if isinstance(error, ps5_saves.NoSpace):
                    break
        if cancelled:
            return done(f'Copia cancelada. Copias nuevas: {new} de {len(chosen)}.')
        if not new and not same:
            raise ValueError('\n'.join(problems[:3]))
        return done('\n'.join((f'Copias nuevas: {new} de {len(chosen)}' if new else 'Las partidas son iguales a la última copia.', *problems[:3])))


@tool('ps5-sites', 'ps5', GROUP, 'Sitios de la PS5', 'Las páginas que levantan los archivos .elf y los homebrews de la PS5. Las que se encuentran quedan guardadas.')
class Ps5Sites:
    def host(c):
        """The console of this session, or the last one. Its pages can be open with the FTP server off."""
        text = (found(c) or {}).get('address') or c.prefs.get('ps5_address', '')
        try:
            return ps5_ftp.address(text)[0] if text else ''
        except ValueError:
            return ''

    def form(c):
        host, known = Ps5Sites.host(c), ps5_sites.saved(c.prefs.get('ps5_sites'))
        if not host:
            return {'fields': start(c)[0] + [info('Buscar primero la PS5.')], 'actions': start(c)[1]}
        now = getattr(c.state, 'ps5_sites', None)
        live = set(now['ports']) if now and now['host'] == host else set()
        fields = [link(site['name'], f'http://{host}:{site["port"]}/', f'Puerto {site["port"]}') for site in known if site['port'] in live]
        if not fields:
            fields.append(info('Ahora no hay ningún sitio abierto en la PS5.'))
        if known:
            fields += [heading('Guardados'), rows([row(site['name'], f'Puerto {site["port"]}', '' if site['port'] in live else 'No está abierto ahora.',
                                                       [action(f'forget:{site["port"]}', 'Olvidar')], ok=True if site['port'] in live else None) for site in known])]
        fields.append(info('Se revisan los puertos habituales y los guardados. Si falta alguno, buscar en todos: puede tardar un minuto.'))
        return {'fields': fields, 'actions': [action('scan', 'Buscar en todos los puertos', job=True)]}

    def run(c, name, progress, cancel):
        if name in ('search', 'other'):
            return connect(c, name)
        host = Ps5Sites.host(c)
        if not host:
            if name == 'look':
                return done('', sites=[])
            raise ValueError('Buscar primero la PS5.')
        known = ps5_sites.saved(c.prefs.get('ps5_sites'))
        if name.startswith('forget:'):
            c.save_prefs(ps5_sites=[site for site in known if str(site['port']) != name[7:]])
            return done('')
        candidates = [site['port'] for site in known] + ps5_sites.USUAL
        live = ps5_sites.look(host, candidates + (ps5_sites.EVERY if name == 'scan' else []), progress, cancel)
        c.state.ps5_sites = {'host': host, 'ports': [site['port'] for site in live]}
        everything = ps5_sites.remember(known, live)
        if everything != known:
            c.save_prefs(ps5_sites=everything)
        if name == 'look':
            return done('', sites=[{**site, 'url': f'http://{host}:{site["port"]}/'} for site in live])
        return done(f'Sitios abiertos en la PS5: {len(live)}')
