"""Install a game sent by the paired Windows library."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil

from . import discovery, installations, layout, pc_transfer, sync_folders
from .models import Entry
from .received_folders import receive

MAX_GAME=256*1024**3
SYSTEM_ALIASES={'gamecube':'gc','nx2':'switch2'}
RETRO={
    'nes':('NES','fceumm',{'.nes','.fds','.zip'}),
    'snes':('Super Nintendo','snes9x',{'.sfc','.smc','.zip'}),
    'n64':('Nintendo 64','mupen64plus_next',{'.n64','.z64','.v64','.zip'}),
    'nds':('Nintendo DS','melonds_ds',{'.nds'}),
    'megadrive':('Mega Drive','genesis_plus_gx',{'.md','.gen','.bin','.zip'}),
    'mastersystem':('Master System','genesis_plus_gx',{'.sms','.zip'}),
    'gamegear':('Game Gear','genesis_plus_gx',{'.gg','.zip'}),
    'mame':('Arcade','mame',{'.zip','.7z','.chd'}),
    'neogeo':('Neo Geo','fbneo',{'.zip','.7z'}),
    'dreamcast':('Dreamcast','flycast',{'.gdi','.chd','.cdi','.m3u'}),
    'naomi':('Naomi','flycast',{'.zip','.7z','.chd'}),
    'atomiswave':('Atomiswave','flycast',{'.zip','.7z','.chd'}),
    'pce':('PC Engine','mednafen_pce_fast',{'.pce','.cue','.chd','.zip'}),
}


def retro_command(core):
    home=Path.home()
    app='org.libretro.RetroArch'
    flatpak=home/'.var/app'/app/'config/retroarch/cores'
    standalone=shutil.which('retroarch')
    candidates=[([standalone],folder) for folder in (home/'.config/retroarch/cores',home/'.local/share/retroarch/cores',Path('/usr/lib/libretro')) if standalone]
    if shutil.which('flatpak') and (home/'.var/app'/app).is_dir():
        candidates.append((['/usr/bin/flatpak','run',app],flatpak))
    for command,folder in candidates:
        choice=folder/(core+'_libretro.so')
        if choice.is_file():return command+['-L',str(choice)]
    return []


def rom_command(store,system,suffix):
    system=SYSTEM_ALIASES.get(system,system)
    spec=discovery.SYSTEMS.get(system)
    if spec:
        label,slug,flags,exts=spec
        if suffix not in exts:return label,[],False,slug
        emulator=discovery.available_emulators(preferences=installations.settings(store)).get(slug)
        return label,(emulator['command']+list(flags) if emulator else []),True,slug
    if system in RETRO:
        label,core,exts=RETRO[system]
        return label,(retro_command(core) if suffix in exts else []),suffix in exts,'retroarch'
    return system,[],False,''


def defaults():
    return {'rom':str(layout.folder('roms')),'port':str(layout.folder('ports')),'orbitals':str(layout.folder('ports')),
            'files':str(layout.root()/'Recibidos-de-Deckstop')}


def compatibility(store,data):
    kind=data.get('type')
    if kind!='rom':return {'supported':kind in ('port','orbitals'),'ready':kind in ('port','orbitals'),'defaults':defaults()}
    system=data.get('system')
    if not isinstance(system,str):raise ValueError('La consola del juego no es válida.')
    label,command,supported,slug=rom_command(store,system,str(data.get('ext','')).lower())
    locations=defaults()
    if re.fullmatch(r'[a-z0-9_-]{1,30}',system):locations['rom']=str(Path(locations['rom'])/SYSTEM_ALIASES.get(system,system))
    return {'supported':supported,'ready':bool(command),'platform':label,'emulator':slug,'defaults':locations}


def member(root,name):
    if not isinstance(name,str) or not name or len(name)>240 or '\\' in name or ':' in name or any(part in ('','.','..') for part in name.split('/')):
        raise ValueError('El archivo de arranque no es válido.')
    return root.joinpath(*PurePosixPath(name).parts)


def target_folder(store,kind,system,destination):
    if destination:
        from .deck_workspace import selected_path
        base,path=selected_path(store,destination)
        if path==base:raise ValueError('Elegir una subcarpeta de la Steam Deck.')
        return path
    path=Path(defaults()[kind])
    if kind=='rom':path=path/SYSTEM_ALIASES.get(system,system)
    for part in (layout.root(),path.parent,path):
        if part.resolve()!=part:raise ValueError('La carpeta de recepción contiene un enlace.')
        part.mkdir(parents=True,exist_ok=True,mode=0o700)
    return path


def save_selection(store,entry,selection):
    if not isinstance(selection,dict):raise ValueError('Elegir cómo sincronizar las partidas del juego.')
    alias='ds-'+entry.metadata['deckstop_source']
    mode=selection.get('mode')
    if mode not in ('game','folder','port'):raise ValueError('Elegir cómo sincronizar las partidas del juego.')
    if entry.kind!='port' and mode=='port' or entry.kind=='port' and mode!='port':
        raise ValueError('Elegir cómo sincronizar las partidas del juego.')
    if selection.get('place'):
        from .deck_workspace import selected_path
        base,directory=selected_path(store,selection['place'])
        if base==directory:raise ValueError('Elegir una subcarpeta de partidas o ajustes.')
    elif entry.kind=='emulated' and entry.metadata.get('deckstop_emulator')=='mgba':
        directory=Path(entry.source).parent
    else:
        raise ValueError('Elegir la carpeta real de partidas en Steam Deck.')
    scope={'mode':mode}
    if mode=='game':scope['stem']=Path(entry.source).stem
    sync_folders.register(store,alias,str(directory),scope=scope)
    return {'alias':alias,'path':str(directory),'folders':sync_folders.folders(store)}


def sent_entry(store,id):
    item=next((item for item in store.load() if item.id==id and item.metadata.get('deckstop_source')),None)
    if not item:raise ValueError('El juego no está disponible en la Steam Deck.')
    return item


def launch_entry(store,entry):
    system=entry.metadata.get('deckstop_system')
    if entry.kind!='emulated' or not system:return entry
    path=Path(entry.source)
    _,command,supported,_=rom_command(store,system,path.suffix.lower())
    if not supported or not command:raise ValueError('Configurar un emulador compatible en Deck Library para abrir este juego.')
    entry.command=command+[str(path)]
    return entry


def native(source):
    with source.open('rb') as stream:header=stream.read(20)
    return (len(header)==20 and header[:6]==b'\x7fELF\x02\x01' and int.from_bytes(header[18:20],'little')==62
            or source.suffix.lower()=='.sh' and re.fullmatch(r'(launch|start|run|play)(?:[-_][a-z0-9]+)?\.sh',source.name,re.I) and header.startswith(b'#!'))


def receive_game(store,manifest,length,stream):
    if not isinstance(manifest,dict):raise ValueError('La ficha del juego no es válida.')
    identifier,title,kind,system=(manifest.get(key) for key in ('id','title','type','system'))
    if (not isinstance(identifier,str) or not re.fullmatch(r'[a-f0-9]{20}',identifier)
        or not isinstance(kind,str) or kind not in defaults() or not isinstance(title,str) or not 1<=len(title.strip())<=160
        or not isinstance(system,str) or not re.fullmatch(r'[a-z0-9_-]{1,30}',system)):
        raise ValueError('La ficha del juego no es válida.')
    label=re.sub(r'[^\w .()-]','_',title).strip('. ')[:55].rstrip('. ') or 'Juego'
    base=target_folder(store,kind,system,manifest.get('destination'))
    main=manifest.get('main','')
    previous=next((item for item in store.load() if item.metadata.get('deckstop_source')==identifier),None)
    info=compatibility(store,{'type':kind,'system':system,'ext':Path(main).suffix.lower() if isinstance(main,str) else ''})

    def validate(payload):
        if kind=='files':return
        source=member(payload,main)
        if not source.is_file():raise ValueError('Falta el archivo principal del juego.')
        if kind in ('port','orbitals') and not native(source):raise ValueError('El lanzador del port no es compatible con SteamOS.')
        if kind=='orbitals':
            original=member(payload,manifest.get('original'))
            if not original.is_file() or original.suffix.lower()!='.nup' or not pc_transfer.VERSION.fullmatch(str(manifest.get('version',''))):
                raise ValueError('Faltan los datos originales del port.')

    result=receive(label+'-'+identifier[:8],length,stream,root=base,maximum=MAX_GAME,validate=validate,reuse=True)
    if kind=='files' or not info['supported']:return {**result,'registered':False,'ready':False},None
    path=Path(result['folder'])
    main_file=member(path,main)
    if kind=='orbitals':
        entry=pc_transfer.register_bundle(store,manifest['version'],main_file,member(path,manifest['original']),profile=pc_transfer.transfer_destination(store)/'profile')
    else:
        entry_id=previous.id if previous else hashlib.sha256(('deckstop:'+identifier).encode()).hexdigest()[:20]
        platform,command,_,slug=rom_command(store,system,main_file.suffix.lower()) if kind=='rom' else ('Linux',[],True,'')
        if kind=='port':
            main_file.chmod(0o700)
            command=[str(main_file)]
            if main_file.suffix.lower()=='.appimage':command.append('--appimage-extract-and-run')
        else:
            command=command+[str(main_file)] if command else ['/usr/bin/false']
        entry=Entry(previous.name if previous else title,command,'emulated' if kind=='rom' else 'port',platform,str(main_file),str(main_file.parent),
                    id=entry_id,cover=previous.cover if previous else '',mods=False,
                    metadata={**(previous.metadata if previous else {}),'deckstop_system':system,'deckstop_emulator':slug})
    entry.metadata['deckstop_source']=identifier
    entry.metadata['deckstop_sync_alias']='ds-'+identifier
    store.merge([entry])
    save=None
    if manifest.get('save'):save=save_selection(store,entry,manifest['save'])
    return {**result,'registered':True,'ready':info['ready'],'id':entry.id,'name':entry.name,'save':save},entry
