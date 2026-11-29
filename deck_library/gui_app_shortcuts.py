"""First-run offer and Settings section for Deck Library's own shortcuts: desktop, task bar and Steam."""
import os,pathlib
import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk,GLib
from . import app_shortcuts,motion
from .inline_pages import InlineDialog
from .installations import save_settings

APP_DIR=pathlib.Path(__file__).resolve().parent.parent


class AppShortcutsMixin:
    def app_shortcut_state(self):
        from .library_app import is_added
        account=self.current_account()
        try:steam=is_added(self.store,[account] if account else [],APP_DIR/'app.py')
        except (OSError,ValueError):steam=False
        return {'desktop':app_shortcuts.has_desktop(),'pinned':app_shortcuts.is_pinned(),'can_pin':app_shortcuts.can_pin(),'steam':steam,'account':bool(account)}

    def apply_app_shortcut(self,kind,enabled):
        """Desktop and task bar change at once; returns an error text or None."""
        try:
            if kind=='desktop':app_shortcuts.set_desktop(enabled,APP_DIR)
            elif kind=='pinned':app_shortcuts.set_pinned(enabled,APP_DIR)
        except (OSError,ValueError) as error:return str(error)
        return None

    def offer_app_shortcuts(self):
        """Ask once, the first time the app opens in Desktop Mode; Settings keeps the same choices available."""
        if self.preferences.get('app_shortcuts_offered') or motion.gaming_mode() or os.environ.get('DECK_LIBRARY_UI_TESTS'):return False
        if getattr(self,'ui_closed',False) or self.pages.get_visible_child_name()=='welcome':return False
        from .gui_widgets import label
        state=self.app_shortcut_state()
        page=InlineDialog(title='Accesos a Deck Library',transient_for=self);body=page.get_content_area();body.set_spacing(14)
        body.pack_start(label('Elegir dónde se quiere tener Deck Library a mano.','subtitle'),False,False,0)
        checks={}
        rows=[('desktop','Acceso directo en el escritorio','Un icono en el escritorio del Modo Escritorio.',True),
              ('pinned','Anclar a la barra de tareas','Queda fijo en la barra inferior del Modo Escritorio.',state['can_pin']),
              ('steam','Agregar a Steam','Aparece en la biblioteca de Steam y se puede abrir desde el Modo Juego.',state['account'])]
        for key,title,detail,possible in rows:
            done=state[key]
            check=Gtk.CheckButton(label=title+(' · ya está' if done else ''));check.set_active(done or possible);check.set_sensitive(possible and not done)
            box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2);box.pack_start(check,False,False,0)
            note=detail if possible or done else ('Iniciar sesión en Steam para agregarlo.' if key=='steam' else 'No se encontró una barra de tareas de Plasma.')
            hint=label(note,'muted');hint.set_margin_start(28);box.pack_start(hint,False,False,0);body.pack_start(box,False,False,0)
            checks[key]=(check,done)
        body.pack_start(label('Se puede cambiar después en Ajustes → Accesos a Deck Library.','muted'),False,False,0)
        page.add_button('Ahora no',Gtk.ResponseType.CANCEL);page.add_button('Aplicar',Gtk.ResponseType.OK)
        def answered(_,response):
            chosen={k for k,(check,done) in checks.items() if check.get_active() and check.get_sensitive() and not done}
            page.destroy()
            self.preferences['app_shortcuts_offered']=True;save_settings(self.preferences,self.store)
            if response!=Gtk.ResponseType.OK:return
            errors=[e for e in (self.apply_app_shortcut(k,True) for k in ('desktop','pinned') if k in chosen) if e]
            if 'steam' in chosen:self.add_library_to_steam()
            if errors:self.message('No se pudieron crear todos los accesos','\n'.join(errors))
            elif chosen:self.toast('Accesos de Deck Library listos')
        page.connect('response',answered);page._mount();return False

    def app_shortcuts_section(self,box):
        from .gui_widgets import label,button
        card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12);card.get_style_context().add_class('card')
        card.pack_start(label('Accesos a Deck Library','title'),False,False,0)
        state=self.app_shortcut_state()
        for key,title,possible in [('desktop','Acceso directo en el escritorio',True),('pinned','Anclar a la barra de tareas',state['can_pin'])]:
            row=Gtk.Box(spacing=12);row.pack_start(label(title),True,True,0)
            switch=Gtk.Switch();switch.set_active(state[key]);switch.set_sensitive(possible or state[key]);switch.set_valign(Gtk.Align.CENTER);row.pack_end(switch,False,False,0)
            def toggled(widget,_,kind=key):
                error=self.apply_app_shortcut(kind,widget.get_active())
                if error:
                    widget.handler_block_by_func(toggled);widget.set_active(not widget.get_active());widget.handler_unblock_by_func(toggled)
                    self.message('No se pudo cambiar el acceso',error)
            switch.connect('notify::active',toggled);card.pack_start(row,False,False,0)
        row=Gtk.Box(spacing=12);row.pack_start(label('Acceso en Steam'),True,True,0)
        if motion.gaming_mode():row.pack_end(label('Abierta desde Steam','muted'),False,False,0)
        elif state['steam']:row.pack_end(label('Ya está en Steam','muted'),False,False,0)
        elif not state['account']:row.pack_end(label('Iniciar sesión en Steam','muted'),False,False,0)
        else:row.pack_end(button('Agregar a Steam',self.add_library_to_steam),False,False,0)
        card.pack_start(row,False,False,0)
        box.pack_start(card,False,False,0);return card
