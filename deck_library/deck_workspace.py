"""Operations the paired desktop can perform on the Deck Library workspace."""
import getpass
import re
from pathlib import Path, PurePosixPath

from . import sync_folders


def roots():
    home=Path.home().resolve()
    return {
        'home':home,
        'config':home/'.config',
        'data':home/'.local/share',
        'steam':home/'.local/share/Steam/steamapps',
        'steam-saves':home/'.local/share/Steam/userdata',
        'media':Path('/run/media')/getpass.getuser(),
        'mounts':Path('/mnt'),
    }


def allowed_segment(name):
    return bool(name and not name.startswith('.') and name not in ('.','..')
                and '\\' not in name and not sync_folders.BAD.search(name)
                and not any(ord(ch)<32 for ch in name)
                and name.casefold() not in ('keyrings','kwalletd','mozilla','chromium','google-chrome','wallet'))


def visible(store,path):
    state=store.root.resolve()
    return path.is_dir() and path.resolve()==path and not path.is_relative_to(state)


def selected_path(store,data):
    available=roots()
    key,relative=data.get('root'),data.get('path','')
    if not isinstance(key,str) or key not in available or not isinstance(relative,str) or len(relative)>1600:
        raise ValueError('Elegir una ubicación de la Steam Deck.')
    base=available[key]
    if relative and not all(allowed_segment(part) for part in relative.split('/')):
        raise ValueError('La ruta de la Steam Deck no es válida.')
    target=base.joinpath(*PurePosixPath(relative).parts)
    if not target.is_relative_to(base) or not visible(store,target):
        raise ValueError('La carpeta de la Steam Deck ya no está disponible.')
    return base,target


def command(store,data,game_action=None):
    action=data.get('action')
    if action=='game-inspect':
        from .deck_game_import import compatibility
        return compatibility(store,data)
    if action=='game-saves':
        from .deck_game_import import sent_entry,save_selection
        return save_selection(store,sent_entry(store,data.get('id')),data.get('selection'))
    if action=='game-save-result':
        from .deck_game_sync import complete
        return complete(store,data.get('request'),data.get('ok'))
    if action=='folders':
        return {'folders':sync_folders.folders(store),'roots':[key for key,path in roots().items() if visible(store,path)]}
    if action in ('browse','register'):
        base,target=selected_path(store,data)
        if action=='register':
            if target==base:
                raise ValueError('Elegir una subcarpeta de partidas o ajustes.')
            sync_folders.register(store,data.get('folder'),str(target))
            return {'folders':sync_folders.folders(store)}
        query=str(data.get('query',''))[:100].casefold()
        children=sorted((item.name for item in target.iterdir() if allowed_segment(item.name)
                         and query in item.name.casefold() and visible(store,item)),key=str.casefold)
        offset=data.get('offset',0)
        offset=max(0,offset) if type(offset) is int else 0
        return {'path':str(target),'children':children[offset:offset+100],'total':len(children)}
    if action=='forget':
        sync_folders.register(store,data.get('folder'))
        return {'folders':sync_folders.folders(store)}
    if action in ('game-rename','game-play','game-favorite'):
        game_id=data.get('id')
        if not isinstance(game_id,str) or not re.fullmatch(r'[a-f0-9]{20}',game_id):
            raise ValueError('El juego no está disponible en la Steam Deck.')
        title=data.get('name','')
        if action=='game-rename' and (not isinstance(title,str) or not 1<=len(title.strip())<=160
                                      or any(ord(char)<32 for char in title)):
            raise ValueError('Ingresar un nombre válido para el juego.')
        if game_action is None:
            raise ValueError('Abrir Deck Library en la Steam Deck para administrar el juego.')
        return game_action(action,game_id,title.strip() if isinstance(title,str) else '')
    raise ValueError('La acción de administración no está disponible.')
