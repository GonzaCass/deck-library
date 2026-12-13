"""Device workspace shared by the Deck Library shell and its settings."""
import time
import threading
from concurrent.futures import Future

from gi.repository import Gtk, GLib, Gio
from .gui_widgets import label, button
from .ui_components import ActionButton, styled
from .lan_transfer import Receiver


class SyncMixin:
    def deckstop_game_action(self,action,game_id,name):
        result=Future()
        def apply():
            if not result.set_running_or_notify_cancel():return False
            try:
                if self.ui_closed:raise ValueError('Abrir Deck Library en la Steam Deck para administrar el juego.')
                entry=next((item for item in self.entries if item.id==game_id),None)
                if entry is None:raise ValueError('El juego no está disponible en la Steam Deck.')
                if action=='game-rename':
                    previous=entry.name
                    entry.name=name
                    try:self.store.save(self.entries)
                    except OSError:
                        entry.name=previous
                        raise
                    self.library_dirty=True
                    if self.pages.get_visible_child_name()=='library':self.render()
                elif action=='game-favorite':self.toggle_favorite(entry)
                elif action=='game-play':
                    if entry.metadata.get('configured') is False:raise ValueError('Preparar el juego en Deck Library antes de iniciarlo.')
                    from .deck_game_import import launch_entry
                    launch_entry(self.store,entry)
                    self.play(entry)
                result.set_result({'id':entry.id,'name':entry.name,'favorite':self.is_favorite(entry)})
            except (OSError,ValueError) as error:result.set_exception(error)
            except Exception as error:
                result.set_exception(ValueError('No se pudo administrar el juego en la Steam Deck.'))
            return False
        GLib.idle_add(apply)
        try:return result.result(timeout=12)
        except TimeoutError as error:
            result.cancel()
            raise ValueError('Deck Library está ocupada. Volver a intentar.') from error

    def linked_receiver(self):
        receiver=getattr(self,'deckstop_receiver',None)
        if receiver and not receiver.closed.is_set():
            return receiver
        def completed(entry):
            if self.ui_closed:
                return False
            self.entries=self.store.load()
            self.library_dirty=True
            self.refresh_platforms()
            self.toast('Juego recibido de Deckstop' if entry.metadata.get('deckstop_source') else 'Port importado')
            return False
        receiver=Receiver(self.store,persistent=True,game_action=self.deckstop_game_action,
                          completed=lambda entry:GLib.idle_add(completed,entry)).start()
        self.deckstop_receiver=receiver
        return receiver

    def start_saved_link(self):
        if not self.ui_closed and (self.store.root/'deckstop-link'/'peer.json').is_file():
            try:self.linked_receiver()
            except (OSError,ValueError):pass
        return not self.ui_closed

    def close_link(self,*_):
        receiver=getattr(self,'deckstop_receiver',None)
        if receiver:
            threading.Thread(target=receiver.close,daemon=True).start()

    def sync_page(self,*_):
        if not self.discard_game_edits():
            return
        box=self.sync_box
        self.reset_page(box)
        heading=styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4),'deckstop-heading')
        heading.pack_start(label('Sincronización con Deckstop','hero'),False,False,0)
        heading.pack_start(label('Bibliotecas, guardados y ajustes en la red local.','muted'),False,False,0)
        self.pin_page_header(box,heading)
        status=label('','status')
        controls=self.card(box,'Conexión')
        controls.pack_start(status,False,False,0)
        try:receiver=self.linked_receiver()
        except (ValueError,OSError) as error:
            status.set_text(str(error))
            controls.pack_start(button('Reintentar',self.sync_page),False,False,0)
            box.show_all()
            self.pages.set_visible_child_name('sync')
            return
        join=Gtk.Box(spacing=10);controls.pack_start(join,False,False,0)
        join.pack_start(button('Generar código',lambda _:start_pair()),False,False,0)
        join.pack_start(button('Quitar vínculo',lambda _:forget()),False,False,0)
        def open_received(*_):
            from .received_folders import inbox
            try:Gio.AppInfo.launch_default_for_uri(inbox().as_uri(),None)
            except (OSError,ValueError,GLib.Error) as error:self.message('Carpetas recibidas',str(error))
        join.pack_start(button('Carpetas recibidas',open_received),False,False,0)
        details=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
        details.set_no_show_all(True)
        controls.pack_start(details,False,False,0)
        details.pack_start(label('Dirección de la Deck','meta'),False,False,0)
        address=Gtk.Entry(text=receiver.endpoint,editable=False)
        details.pack_start(address,False,False,0)
        details.pack_start(label('Código de vinculación','meta'),False,False,0)
        code=Gtk.Entry(editable=False);details.pack_start(code,False,False,0)

        def start_pair():
            if receiver.peer and not self.confirm('Volver a vincular','El nuevo vínculo sustituirá al anterior.','Generar código'):
                return
            code.set_text(receiver.open_pairing())
            details.set_no_show_all(False)
            details.show_all()

        def forget():
            if receiver.peer and self.confirm('Quitar vínculo','Deckstop dejará de acceder a esta Deck.','Quitar vínculo'):
                receiver.revoke()
                status.set_text('Sin vincular')

        from . import sync_folders
        game=self.card(box,'Carpetas de partidas y ajustes')
        game.pack_start(label('Configurar el mismo identificador en ambos equipos.','muted'),False,False,0)
        config=Gtk.Box(spacing=8)
        folder_name=Gtk.Entry(placeholder_text='Identificador')
        folder_name.get_accessible().set_name('Identificador')
        config.pack_start(folder_name,True,True,0)
        config.pack_start(button('Elegir carpeta',lambda _:register()),False,False,0)
        game.pack_start(config,False,False,0)
        folder_rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
        game.pack_start(folder_rows,False,False,0)
        result=label('','status')
        game.pack_start(result,False,False,0)
        actions=[]

        def register():
            value=self.pick_file('Elegir carpeta de partidas o ajustes',folder=True)
            if not value:return
            try:
                sync_folders.register(self.store,folder_name.get_text(),value)
                folder_name.set_text('')
                fill_folders()
                refresh()
            except (ValueError,OSError) as error:self.message('No se pudo agregar la carpeta',str(error))

        def forget_folder(name):
            sync_folders.register(self.store,name)
            fill_folders()
            refresh()

        def queue(action,folder=None,game_id=None):
            if not receiver.peer or any(receiver.jobs):
                return
            if action!='game' and not self.confirm('Sincronizar carpeta','Los archivos que se sustituyan tendrán una copia de respaldo.','Sincronizar'):
                return
            receiver.results=[]
            receiver.jobs.append({'action':action,'kind':'folder','folder':folder,'id':game_id})
            result.set_text('En espera de Deckstop…')

        def fill_folders():
            actions.clear()
            for child in folder_rows.get_children():folder_rows.remove(child)
            for name,directory in sync_folders.folders(self.store).items():
                row=Gtk.Box(spacing=6)
                title=label(name,'title')
                title.set_tooltip_text(directory)
                row.pack_start(title,True,True,0)
                for caption,action in (('Sincronizar cambios','merge'),('Traer','send'),('Enviar','receive')):
                    control=button(caption,lambda _,a=action,n=name:queue(a,n))
                    row.pack_start(control,False,False,0)
                    actions.append(control)
                row.pack_start(button('Desvincular carpeta',lambda _,n=name:forget_folder(n)),False,False,0)
                folder_rows.pack_start(row,False,False,0)
            folder_rows.show_all()
        fill_folders()
        remote=self.card(box,'Biblioteca de Deckstop')
        search=Gtk.SearchEntry(placeholder_text='Buscar en Deckstop')
        remote.pack_start(search,False,False,0)
        rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
        remote.pack_start(rows,False,False,0)
        drawn=None

        def refresh(*_):
            nonlocal drawn
            if self.ui_closed or self.pages.get_visible_child_name()!='sync':
                return False
            connected=bool(receiver.peer) and time.monotonic()-receiver.last<16
            status.set_text('Deckstop conectado' if connected else 'Vínculo guardado · PC fuera de línea' if receiver.peer else 'Sin vincular')
            if receiver.peer and not receiver.pair_until:
                details.hide()
            for item in actions:
                item.set_sensitive(connected and not receiver.jobs)
            if receiver.results:
                result.set_text(receiver.results[-1])
            query=search.get_text().casefold().strip()
            receiver.desktop_search=query
            current=(receiver.desktop_catalog,query)
            if drawn!=current:
                drawn=current
                for child in rows.get_children():
                    rows.remove(child)
                matches=[item for item in receiver.desktop_catalog if query in item['name'].casefold()]
                for item in matches:
                    line=styled(Gtk.Box(spacing=12),'remote-game-row')
                    line.pack_start(label(item['name'],'title'),True,True,0)
                    line.pack_end(label(item['platform'],'meta'),False,False,0)
                    if item.get('transfer'):
                        transfer=ActionButton('Preparar en la Deck','download',lambda _,key=item['id']:queue('game',game_id=key),'quiet')
                        line.pack_end(transfer,False,False,0)
                    rows.pack_start(line,False,False,0)
                if not matches:rows.pack_start(label('No hay juegos para mostrar.','muted'),False,False,0)
                rows.show_all()
            return True

        search.connect('search-changed',refresh)
        box.show_all()
        self.pages.set_visible_child_name('sync')
        refresh()
        GLib.timeout_add_seconds(2,refresh)
