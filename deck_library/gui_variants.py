"""Visible gameplay evidence and alternative ports, shared by catalog and library."""
import threading
from gi.repository import Gtk,GLib
from . import port_variants
from .ui_components import badge,text,ActionButton,Reveal

EXPLANATIONS={
 'verified':'La prueba corresponde a este repositorio y a esta versión. Revisar las limitaciones de la partida probada.',
 'version-unknown':'Hay una prueba de esta variante, pero falta confirmar la versión disponible.',
 'different-version':'La prueba corresponde a otra versión. Esta versión todavía no está validada.',
 'other-variant':'La prueba corresponde a otro repositorio. Esta variante todavía no está validada.',
 'unvalidated':'Todavía no hay una prueba de juego para esta variante. No significa que sea incompatible.'
}

class VariantsMixin:
    def port_variant_index(self,items=None):
        return port_variants.Index(self.catalog_entries() if items is None else items,self.entries)

    def variant_badge(self,assessment):
        control=badge(assessment['label'],assessment['tone'],42)
        control.set_tooltip_text(assessment['issue'] or EXPLANATIONS[assessment['state']]);return control

    def open_port_variant(self,item,page=None):
        if page is not None:page.response(Gtk.ResponseType.CLOSE)
        GLib.idle_add(lambda:(self.port_details(item),False)[1])

    def open_port_card(self,item):
        """A game with several ports first asks which one to open, most-starred on top."""
        index=self.port_variant_index()
        if index.alternatives(item):return self.port_variant_chooser(item,index)
        return self.port_details(item)

    def port_variant_chooser(self,item,index=None):
        from .inline_pages import InlineDialog
        from . import repo_info,ports,port_patterns
        index=index or self.port_variant_index()
        variants=[index.items.get(item['repository'].casefold(),item)]+list(index.alternatives(item))
        title,_=port_patterns.resolve_game_identity(item)
        page=InlineDialog(title=(title or item['name'])+' · variantes',transient_for=self);body=page.get_content_area();body.set_spacing(12)
        body.pack_start(text('Cada variante es un port distinto, de otro repositorio. Arriba la que tiene más estrellas en GitHub.','subtitle',85),False,False,0)
        status=text('Consultando GitHub…','meta',85);body.pack_start(status,False,False,0)
        rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10);body.pack_start(rows,False,False,0)
        installed={r.casefold() for r in ports.records(self.store)}
        def day(value):return '/'.join(reversed(value.split('-'))) if value else 'sin dato'
        def choose(_,candidate):
            page.destroy();GLib.idle_add(lambda:(self.port_details(candidate),False)[1])
        def fill(info):
            if page._closed:return False
            for child in rows.get_children():child.destroy()
            ordered=repo_info.order(repo_info.distinct(variants,info),info) if info else variants
            top=ordered[0]['repository'].casefold() if info and (info.get(ordered[0]['repository'].casefold()) or {}).get('stars') else None
            for candidate in ordered:
                key=candidate['repository'].casefold();data=info.get(key) or {}
                card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6);card.get_style_context().add_class('card')
                head=Gtk.Box(spacing=8);head.pack_start(text(candidate['repository'],'title',60),False,False,0)
                if key==top:head.pack_start(badge('Más estrellas','blue',16),False,False,0)
                if key in installed:head.pack_start(badge('Instalada','green',12),False,False,0)
                card.pack_start(head,False,False,0)
                if data:
                    line='★ '+str(data['stars'])+' estrellas · creada el '+day(data['created'])+' · última actualización el '+day(data['updated'])
                    if data.get('archived'):line+=' · archivada'
                else:line='Sin datos de GitHub' if key.startswith('web/') or not info else 'No se pudieron leer los datos de GitHub'
                card.pack_start(text(line,'meta',85),False,False,0)
                card.pack_start(self.variant_badge(index.assess(candidate)),False,False,0)
                card.pack_start(ActionButton('Ver esta variante','controller',lambda w,c=candidate:choose(w,c),'primary' if key==(top or ordered[0]['repository'].casefold()) else 'steam-outline'),False,False,0)
                rows.pack_start(card,False,False,0)
            status.set_text('' if info else 'Sin conexión con GitHub: se muestran sin ordenar.');status.set_visible(not info)
            rows.show_all();self.refresh_layout();return False
        fill({})
        status.set_text('Consultando GitHub…');status.show()
        def work():
            try:info=repo_info.get(self.store,[v['repository'] for v in variants])
            except Exception:info={}
            GLib.idle_add(fill,info)
        threading.Thread(target=work,daemon=True).start()
        page.add_button('Volver',Gtk.ResponseType.CLOSE);page.connect('response',lambda *_:page.destroy());page._mount();return page

    def build_port_evidence(self,parent,item,page,index):
        assessment=index.assess(item);panel=self.card(parent,'Prueba de juego en Steam Deck')
        panel.pack_start(self.variant_badge(assessment),False,False,0)
        panel.pack_start(text(assessment['issue'] or EXPLANATIONS[assessment['state']],'muted',85),False,False,0)
        report=assessment['report']
        if report:
            panel.pack_start(text('Variante probada: '+report['repository'],'meta',85),False,False,0)
            panel.pack_start(text('Versión probada: '+report['version']+' · '+report['program'],'meta',85),False,False,0)
            detail=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
            for value in (report['result'],report['limitations'],'Fecha del registro: '+report['date'],'Steam Deck OLED' if report['hardware']=='steam-deck-oled' else 'Steam Deck LCD'):detail.pack_start(text(value,'muted',85),False,False,0)
            panel.pack_start(Reveal('Ver condiciones de la prueba',detail),False,False,0)
            if report['repository'].casefold()!=item['repository'].casefold():
                target=index.items.get(report['repository'].casefold())
                if target:panel.pack_start(ActionButton('Ver variante probada','check',lambda _:self.open_port_variant(target,page),'steam-outline'),False,False,0)
        installed=index.installed(item,self.entries)
        unidentified=self.catalog_installation(item)
        if unidentified and unidentified.get('unidentified'):
            panel.pack_start(text('Se encontró un port con nombre similar, pero su repositorio no está identificado.','muted',85),False,False,0)
        for entry in installed:
            actual=port_variants.entry_item(entry);state=index.assess(actual,actual['release_version'])
            panel.pack_start(text('Instalada: '+actual['repository']+' · '+(actual['release_version'] or 'Versión sin identificar'),'meta',85),False,False,0)
            panel.pack_start(self.variant_badge(state),False,False,0)
            if actual['repository'].casefold()!=item['repository'].casefold():panel.pack_start(text('Hay otra variante instalada. No se reemplaza al instalar esta.','muted',85),False,False,0)
            from . import broken_bond
            if actual['repository'].casefold()==broken_bond.ORIGINAL and broken_bond.status(entry,self.store)=='migrate':
                def repair(_,entry=entry):
                    page.response(Gtk.ResponseType.CLOSE);GLib.idle_add(lambda:(self.repair_broken_bond(entry),False)[1])
                panel.pack_start(ActionButton('Cambiar a la variante probada','sliders',repair,'violet'),False,False,0)
        alternatives=index.alternatives(item)
        if alternatives:
            rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
            rows.pack_start(text('Cada repositorio es una variante independiente. Se comparan las pruebas disponibles; la versión más nueva o un porcentaje alto no validan el juego.','muted',85),False,False,0)
            for candidate in alternatives:
                row=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6)
                row.pack_start(text(candidate['repository'],'title',75),False,False,0)
                row.pack_start(self.variant_badge(index.assess(candidate)),False,False,0)
                row.pack_start(ActionButton('Ver esta variante','controller',lambda _,i=candidate:self.open_port_variant(i,page),'quiet'),False,False,0);rows.pack_start(row,False,False,0)
            panel.pack_start(Reveal('Comparar variantes · '+str(len(alternatives)+1),rows),False,False,0)

    def build_game_variant_notice(self,entry,parent):
        if not entry.metadata.get('port_repository'):return
        item=port_variants.entry_item(entry);index=self.port_variant_index();assessment=index.assess(item,item['release_version'])
        if not index.alternatives(item) and not assessment['report'] and not assessment['issue']:return
        row=self.card(parent,'Prueba de juego en Steam Deck')
        row.pack_start(self.variant_badge(assessment),False,False,0)
        row.pack_start(text('Variante instalada: '+item['repository']+' · '+(item['release_version'] or 'Versión sin identificar'),'meta',85),False,False,0)
        if assessment['state']!='verified':row.pack_start(text(assessment['issue'] or EXPLANATIONS[assessment['state']],'muted',85),False,False,0)
        target=index.items.get(item['repository'].casefold(),item)
        row.pack_start(ActionButton('Ver prueba y variantes','check',lambda _:self.open_port_variant(target),'quiet'),False,False,0)
