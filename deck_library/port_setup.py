"""What an installed port still needs, which of the player's own games can fill it, and which emulated games have a port."""
import pathlib,re
from . import port_media,ports
from .models import Store,atomic_json

KEYS=('original_data','disc','rom','wiiu','bios')
SWITCH=('.nsp','.xci')
LIMIT=12

def find_record(store,repository):
    """(name used in ports.json, record); a repository's capital letters may have changed since it was installed."""
    wanted=repository.casefold()
    return next(((key,value) for key,value in ports.records(store).items() if key.casefold()==wanted),(repository,None))

def title_of(item):
    from .port_patterns import resolve_game_identity
    return resolve_game_identity(item)[0] or item.get('game_title') or item.get('name') or ''

def platform_of(item):
    from .originals import platform_key
    from .port_patterns import resolve_game_identity
    return platform_key(resolve_game_identity(item)[1] or item.get('original_platform') or item.get('platform') or '')

def exact_title(first,second):
    from .originals import key
    a,b=key(first),key(second);return bool(a) and a==b

def same_title(first,second):
    """The same game, or a collection port against one of its games (Guitar Hero and Guitar Hero II)."""
    from .originals import key
    a,b=key(first),key(second)
    return bool(a and b) and (a==b or len(min(a,b,key=len))>=8 and (a in b or b in a))

# --- the port's own instructions ----------------------------------------------------------------

def readme(store,repository,online=False):
    """The project's README as plain text, kept for a week. Only asked for from the network during an installation."""
    import hashlib,time
    if not ports.valid_repository(repository) or repository.casefold().startswith('web/'):return ''
    path=pathlib.Path(store.root)/'catalog-readmes'/(hashlib.sha256(repository.casefold().encode()).hexdigest()[:24]+'.md')
    try:
        if path.is_file() and (not online or time.time()-path.stat().st_mtime<7*86400):return path.read_text(encoding='utf-8',errors='replace')
    except OSError:pass
    if not online:return ''
    import urllib.request
    try:
        request=urllib.request.Request('https://raw.githubusercontent.com/'+repository+'/HEAD/README.md',headers={'User-Agent':'DeckLibrary'})
        with urllib.request.urlopen(request,timeout=15) as answer:text=answer.read(port_media.MAX_DOC*2).decode('utf-8','replace')
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding='utf-8');return text
    except (OSError,ValueError):return ''

def hint_for(store,record,folder=None):
    folder=pathlib.Path(folder or ports.folder_for(record))
    return port_media.detect(folder,readme(store,record['repository']))

# --- the player's own copies --------------------------------------------------------------------

def rom_folders(home,platform):
    from .originals import platform_key
    from .port_patterns import PATTERNS
    names={p['roms_folder'] for name,p in PATTERNS.items() if p.get('roms_folder') and platform_key(name)==platform}
    # EmuDeck and ES-DE do not use the same folder name for every system.
    names|={'playstation':{'psx','ps1'},'gamecube':{'gc','gamecube'},'nintendo3ds':{'3ds','n3ds'},'supernintendo':{'snes','sfc'},'segagenesis':{'genesis','megadrive'}}.get(platform,set())
    roots=[pathlib.Path(home)/'Emulation/roms',pathlib.Path(home)/'DeckLibrary/roms']
    try:
        from .installations import emudeck_paths
        roots.insert(0,pathlib.Path(emudeck_paths(home)['roms']))
    except (OSError,KeyError,TypeError):pass
    result=[]
    for root in dict.fromkeys(roots):
        for name in sorted(names):
            for folder in (root/name,root/name/'roms'):
                if folder.is_dir():result.append(folder)
    return result+[p for p in (pathlib.Path(home)/'Downloads',pathlib.Path(home)/'DeckLibrary/iso') if p.is_dir()]

def own_copies(item,entries,accepts,home=None):
    """Games already on this Deck that could be the original, the ones with the same title first."""
    from .originals import platform_key
    home=pathlib.Path(home or pathlib.Path.home());title=title_of(item);platform=platform_of(item);found={}
    def add(path,name,where):
        path=pathlib.Path(path)
        try:
            if not accepts(path) or not path.is_file() or not path.stat().st_size:return
            real=str(path.resolve());size=path.stat().st_size
        except OSError:return
        if real in found:return
        # A BIN next to its CUE is the same disc: only the sheet is offered.
        if path.suffix.lower()=='.bin' and path.with_suffix('.cue').is_file():return
        # An update or DLC file never works as the game itself.
        if path.suffix.lower() in SWITCH and is_update(path):return
        found[real]={'path':str(path),'name':name,'where':where,'match':same_title(name,title) or same_title(path.stem,title),'exact':exact_title(name,title) or exact_title(path.stem,title),'size_gb':round(size/1024**3,1)}
    for entry in entries:
        if entry.kind=='emulated' and entry.source and (not platform or platform_key(entry.platform)==platform):add(entry.source,entry.name,'library')
    for folder in rom_folders(home,platform):
        try:
            for path in list(folder.iterdir())[:2000]:
                row_title=same_title(path.stem,title)
                # Loose files outside a console folder only count when the name is this game's.
                if folder.name in ('Downloads','iso') and not row_title:continue
                add(path,path.stem,'folder')
        except OSError:pass
    return sorted(found.values(),key=lambda r:(not r['exact'],not r['match'],r['name'].casefold()))[:LIMIT]

# --- Switch games that have to be unpacked first ------------------------------------------------

TITLE_ID=re.compile(r'(?<![0-9A-Fa-f])(01[0-9A-Fa-f]{14})(?![0-9A-Fa-f])')

def title_id(path):
    found=TITLE_ID.search(pathlib.Path(path).name);return found[1].lower() if found else ''

def is_update(path):
    """An update ends in 800; a DLC belongs to the next block of 0x1000."""
    value=title_id(path);return bool(value) and int(value,16)&0x1fff!=0

def update_for(path):
    """The newest update of the same game next to it, found by Title ID; '' when there is none."""
    path=pathlib.Path(path);base=title_id(path)
    if not base:return ''
    wanted=format(int(base,16)+0x800,'016x');found=[]
    try:
        for near in (path.parent,*[p for p in path.parent.iterdir() if p.is_dir() and not p.is_symlink()][:60]):
            for file in near.iterdir():
                if file.suffix.lower() in ('.nsp',) and title_id(file)==wanted and file.is_file():
                    version=re.search(r'\[v(\d+)\]',file.name,re.I);found.append((int(version[1]) if version else 0,str(file)))
    except OSError:pass
    return max(found)[1] if found else ''

SWITCH_MINIMUM={'revivedx/savagewindrecomp':{'label':'1.9.0','version':1114112}}

def convert(store,repository,path,progress=print,cancel=None,preferences=None):
    """Unpack the emulator's XCI/NSP (with its update) into the folder the port asks for. The original stays where it is."""
    from . import switch_extract as sx
    preferences=preferences or {};keys=sx.find_keys(extra=[preferences.get('switch_keys') or ''])
    if not keys:raise ValueError('Falta prod.keys. Copiar las claves propias en el emulador de Switch y volver a intentar.')
    minimum=SWITCH_MINIMUM.get(repository.casefold());update=update_for(path)
    if minimum and not update and not re.search(r'\[v0\]',pathlib.Path(path).name,re.I):update=''
    tool=sx.tool_path(store,preferences) or sx.fetch_nstool(store,progress=progress,cancel=cancel)
    root=preferences.get('switch_root') or sx.default_root()
    return sx.Job(tool,keys[0],progress=progress,cancel=cancel).convert(path,root,update or None,minimum)['path']

# --- what is missing ----------------------------------------------------------------------------

LABELS={'rom':'ROM','disc':'Disco del juego','bios':'BIOS','wiiu':'Juego de Wii U','original_data':'Archivos del juego'}

def pairs(entries):return [(e.name,e.source) for e in entries if e.source]

def needs(record,entries,home=None):
    """One row per file a reviewed port asks for: {'key','label','ok','text'}."""
    rows=[]
    for key in KEYS:
        if not record.get(key):continue
        only={**record,**{k:None for k in KEYS if k!=key}}
        for ok,text in ports.requirements(only,pairs(entries),home):rows.append({'key':key,'label':LABELS[key],'ok':ok,'text':text})
    return rows

def accepted(record,key):
    if key=='bios':return ('.bin','.rom')
    if key=='disc':return ('.cue','.bin','.iso')
    if key=='wiiu':return tuple(record['wiiu'].get('exts') or ('.wux','.wud','.wua'))
    if key=='rom':
        return tuple(sorted({pathlib.Path(n).suffix.lower() for n in (record['rom'].get('sha1') or {}).values()}|({'.smc'} if record['rom'].get('strip_header') else set())))
    kind=(record.get('original_data') or {}).get('kind')
    return SWITCH if kind=='switch-dump' else ('.nup',) if kind=='nup' else ('.iso','.xiso')

def status(item,store=None,entries=None,home=None):
    """Everything the port page needs to say what is left to do, in one state:

    not_installed, missing (its folder is gone), needs_files, needs_prepare, asks (the port has its own wizard) or ready."""
    store=store or Store();entries=store.load() if entries is None else entries
    name,record=find_record(store,item['repository'])
    result={'repository':item['repository'],'state':'not_installed','needs':[],'candidates':[],'extensions':[],'folder':'','help':'','convert':False,'key':'','note':''}
    if not record:return result
    if record.get('setup')=='kit':record=ports.refresh_kit(store,name,home)
    from .port_locations import executable_in
    try:folder=ports.folder_for(record,home)
    except ValueError:folder=None
    if folder is None or not folder.is_dir() or record.get('executable') and not executable_in(folder,record):return {**result,'state':'missing'}
    if record.get('built'):return {**result,'state':'ready','folder':str(folder)}
    result['folder']=str(folder);item={**item,'original_platform':record.get('original_platform') or ''}
    if record.get('setup'):
        rows=needs(record,entries,home);result['needs']=rows;missing=next((r for r in rows if r['ok'] is not True),None)
        if missing is None and record['setup']=='switch_launcher':
            from .switch_port import older_build
            if older_build(record,home):result['note']='El port se actualizó. Si al abrirlo lo pide, elegir «Set up game files» para compilar el juego otra vez: tarda unos minutos.'
        if missing is None:return {**result,'state':'ready' if record.get('configured') else 'needs_prepare'}
        key=missing['key'];extensions=accepted(record,key);switch=(record.get('original_data') or {}).get('kind')=='switch-dump' and key=='original_data'
        rows=[] if key=='bios' else own_copies(item,entries,lambda p:p.suffix.lower() in extensions,home)
        # A game of another name cannot pass the check of an exact edition; offering it would only lead to an error.
        return {**result,'state':'needs_files','key':key,'extensions':[e.lstrip('.') for e in extensions],'candidates':[r for r in rows if r['match']],'convert':switch,'help':record.get('source_note') or ''}
    hint=hint_for(store,record,folder)
    if hint and hint['score']>=4:
        found=port_media.present(folder,hint);relative=hint['folder'] if hint['folder']!='.' else ''
        result.update(extensions=hint['extensions'],folder=str(folder/relative),help=hint['text'])
        if found:return {**result,'state':'ready','needs':[{'key':'media','label':LABELS['disc'],'ok':True,'text':p.name} for p in found[:6]]}
        return {**result,'state':'needs_files','key':'media','candidates':own_copies(item,entries,lambda p:port_media.accepts(hint,p),home)}
    text=port_media.asks_itself('\n\n'.join([*[t for _,_,t in port_media.documents(folder)],readme(store,record['repository'])]))
    if text or record.get('preparation')=='launcher':
        from .port_patterns import classify_port
        extensions=tuple(e.lstrip('*') for e in classify_port(item)['extensions'])
        rows=own_copies(item,entries,lambda p:p.suffix.lower() in extensions,home) if extensions else []
        return {**result,'state':'asks','help':text or record.get('source_note') or '','candidates':[r for r in rows if r['match']]}
    return {**result,'state':'ready'}

def use(item,path,store=None,progress=print,cancel=None,preferences=None,home=None):
    """Give the port one of the player's files. Reviewed ports check the exact edition; the rest get it in the folder they document."""
    store=store or Store();name,record=find_record(store,item['repository'])
    if not record:raise ValueError('Instalar el port antes de elegir el juego.')
    path=pathlib.Path(path).expanduser()
    if not path.exists():raise ValueError('El archivo elegido ya no está en esa ubicación.')
    if record.get('setup'):
        if (record.get('original_data') or {}).get('kind')=='switch-dump' and path.is_file():path=pathlib.Path(convert(store,name,path,progress,cancel,preferences))
        keys=[k for k in KEYS if record.get(k)];error=None
        waiting=[r['key'] for r in needs(record,store.load(),home) if r['ok'] is not True]
        for key in sorted(keys,key=lambda k:k not in waiting):
            try:ports.set_input(name,key,path,store);return {'key':key,'path':str(path)}
            except (ValueError,OSError) as problem:error=error or problem
        raise error or ValueError('Este port no admite ese archivo.')
    folder=ports.folder_for(record,home);hint=hint_for(store,record,folder)
    if not hint or hint['score']<4:raise ValueError('Este port pide el archivo al abrirse. Elegirlo desde su propia ventana.')
    placed=port_media.place(folder,hint,path,progress,cancel)
    saved=ports.records(store);saved[name]['media']=[{'source':str(path),'target':p.relative_to(folder.resolve()).as_posix()} for p in placed];atomic_json(pathlib.Path(store.root)/'ports.json',saved)
    return {'key':'media','path':str(placed[0])}

def replaced_folder(record,since,home=None):
    """The copy of the previous version that an update has just set aside."""
    folder=ports.folder_for(record,home);old=folder.parent/'.deck-library-replaced'
    try:rows=[p for p in old.glob(folder.name+'-*') if p.is_dir() and re.fullmatch(r'\d{8}T\d{6}',p.name[len(folder.name)+1:]) and p.stat().st_ctime>=since-2]
    except OSError:return None
    return max(rows,key=lambda p:p.name,default=None)

def finish(item,store=None,progress=print,cancel=None,since=None,home=None):
    """After installing or updating: bring the player's files over, detect the original and prepare the game when nothing is missing."""
    store=store or Store();name,record=find_record(store,item['repository']);entries=store.load()
    if not record:raise ValueError('Este port no fue instalado por Deck Library.')
    readme(store,record['repository'],online=True)
    if not record.get('setup'):
        folder=ports.folder_for(record,home);hint=hint_for(store,record,folder)
        previous=replaced_folder(record,since,home) if since else None
        if previous and hint:port_media.carry_over(previous,folder,hint)
        result=status(item,store,entries,home)
        exact=[c for c in result['candidates'] if c['exact']]
        # One copy with exactly this title: use it. Several, or a similar name, are the player's choice.
        if result['state']=='needs_files' and len(exact)==1:
            try:use(item,exact[0]['path'],store,progress,cancel,home=home);return status(item,store,entries,home)
            except (ValueError,OSError):pass
        return result
    result=status(item,store,entries,home)
    if result['state']=='needs_prepare':
        from . import buildenv
        if record['setup'] in ('kit','openpete','zelda3') and not buildenv.installed():
            progress('Instalando las herramientas de compilación (solo la primera vez)');buildenv.install(progress)
        progress('Preparando el juego')
        ports.configure(name,store,pairs(entries),progress,**({'home':home} if home else {}),**({'cancel':cancel} if cancel is not None else {}))
        result=status(item,store,entries,home)
    return result

# --- emulated games with a port -----------------------------------------------------------------

def runs_here(item):
    """Phone or Mac releases cannot be installed on a Steam Deck; without a list of systems, the port gets the benefit of the doubt."""
    systems={str(name).lower() for name in item.get('supported_os') or ()}
    return not systems or bool(systems&{'linux','windows','steamos','steam deck'})

def native_ports(entry,catalog,store=None,entries=None):
    """Catalog ports of the same game and console as an emulated entry, installed ones first."""
    from .originals import platform_key
    if entry.kind!='emulated':return []
    store=store or Store();entries=store.load() if entries is None else entries;saved={k.casefold():v for k,v in ports.records(store).items()};rows=[]
    console=platform_key(entry.platform)
    for item in catalog:
        if item.get('package_role') in ('source-only','build-tool') or not runs_here(item) or not exact_title(title_of(item),entry.name) or platform_of(item)!=console:continue
        repository=item['repository'];record=saved.get(repository.casefold())
        linked=next((e for e in entries if e.kind=='port' and str(e.metadata.get('port_repository','')).casefold()==repository.casefold()),None)
        working=bool(record and linked and linked.source and pathlib.Path(linked.source).exists())
        rows.append({'repository':repository,'name':item.get('name') or repository,'title':title_of(item),'installed':bool(record),'working':working,'game_id':linked.id if linked else ''})
    return sorted(rows,key=lambda r:(not r['working'],not r['installed'],r['name'].casefold()))[:6]

# --- picking a file by hand ---------------------------------------------------------------------

def browse(path='',extensions=(),home=None,media=('/run/media','/media','/mnt'),hidden=False):
    """One folder for the file picker: visible folders, and only files a port could use. Limited to home and removable drives."""
    home=pathlib.Path(home or pathlib.Path.home()).resolve();roots=[home,*[pathlib.Path(m).resolve() for m in media if pathlib.Path(m).is_dir()]]
    target=pathlib.Path(path).expanduser().resolve() if path else home
    if not any(target==r or target.is_relative_to(r) for r in roots):raise ValueError('Solo se pueden elegir archivos de la carpeta personal o de una unidad conectada.')
    if not target.is_dir():raise ValueError('La carpeta ya no existe.')
    every='*' in extensions;wanted={'.'+e.lower().lstrip('.') for e in extensions if e} or {'.'+e for e in port_media.EXTENSIONS};folders=[];files=[]
    for child in sorted(target.iterdir(),key=lambda p:p.name.casefold())[:3000]:
        if child.name.startswith('.') and not hidden:continue
        try:
            if child.is_dir():folders.append({'name':child.name,'path':str(child)})
            elif every or child.suffix.lower() in wanted:files.append({'name':child.name,'path':str(child),'size_gb':round(child.stat().st_size/1024**3,2)})
        except OSError:continue
    places=[{'name':'Carpeta personal','path':str(home)}]
    for label,where in (('Descargas',home/'Downloads'),('ROMs de EmuDeck',home/'Emulation/roms')):
        if where.is_dir():places.append({'name':label,'path':str(where)})
    for root in roots[1:]:
        for drive in [p for p in (*root.glob('*'),*root.glob('*/*')) if p.is_mount()]:places.append({'name':'Unidad '+drive.name,'path':str(drive)})
    parent=target.parent if target not in roots and any(target.parent==r or target.parent.is_relative_to(r) for r in roots) else None
    return {'path':str(target),'parent':str(parent) if parent else '','places':places,'folders':folders[:500],'files':files[:500]}
