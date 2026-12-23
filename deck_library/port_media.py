"""Find out where a port wants the original game, and put the player's own copy there.

Many ports only ask for a disc image or ROM inside one of their folders. Their own documentation says which one, so it is
read as plain text: nothing in it is executed, and only a folder inside the port can come out of it."""
import os,pathlib,re,shutil

# Longest first, so "chd" is not read as "ch" or "xiso" as "iso".
EXTENSIONS=('xiso','iso','cue','bin','chd','cso','img','z64','n64','v64','sfc','smc','gba','gbc','gb','nes','nds','3ds','cci','nsp','xci','nup','wbfs','rvz','gcm','ciso','wux','wud','wua','rom','wad','pak','pk3','mpq','grp','big','dol','elf','xex','xbe','zip')
# These also name ordinary files (a port's own archive, a program): they only count next to a verb that asks for them.
AMBIGUOUS={'zip','bin','elf','dol','big','img','pak','xex','xbe'}
FOLDERS=('original_isos','original_iso','discimage','discimages','disc_image','disc_images','isos','iso','roms','rom','disc','discs','disk','gamefiles','game_files','gamedata','game_data','game','games','original','originals','orig','dump','assets','data','input','inputs','baserom','baseroms')
NOT_FOLDERS={'src','source','build','docs','doc','tools','cmake','include','lib','libs','bin','out','scripts','test','tests','node_modules','.git','http','https','github','linux','windows','macos','win32','win64','x64','x86','x86_64','release','releases','debug','or','and','usr','home','etc','opt','appdata','users','recompiledfuncs','saves','save','savedata','mods','mod','bios','licenses','third-party-licenses','cache','logs','config','exefs','romfs','sce_module','sce_sys','textures','screenshots','patches','switch','documents','downloads','backups',*EXTENSIONS}-{'rom'}
# Files of a game folder, saves or firmware: naming one does not say where a disc or ROM goes.
NOT_ORIGINALS=re.compile(r'^(?:eboot|eeprom|param|gamedata|gamecontrollerdb|scph.*|ps[-_]?bios.*|bios.*|openbios.*|rtc|sram|memcard.*|autoexec)\.',re.I)
VERB=re.compile(r'\b(?:put|placed? (?:at|in|inside)|place|copy|drop|supply|rename|colocar|coloc[aá]|copiar|copi[aá]|poner|pon[eé]|mover|coloque|colocar|placer|copier|kopier\w*|legen?)\b',re.I)
EXT=re.compile(r'(?<![\w/])\*?\.('+'|'.join(EXTENSIONS)+r')\b|\b('+'|'.join(e for e in EXTENSIONS if e not in AMBIGUOUS and e not in ('rom','big','pak'))+r')s?\b(?=\s+(?:file|image|rom|dump|disc|game|archivo|imagen))|\b(ISO|XISO|CHD|NSP|XCI|NUP|ROM)s?\b')
TICKED=re.compile(r'`([^`\n]{1,80})`')
PATH=re.compile(r'(?<![\w:/.$~%\\-])(?:\./)?([A-Za-z0-9_][\w.-]*(?:/[\w.-]+){0,3})/(?![\w/])')
WORD_FOLDER=re.compile(r'\b(?:the|a|your|la|el|carpeta|directorio)?\s*["“\'*]*([A-Za-z0-9_-]{2,30})["”\'*]*\s+(?:sub)?(?:folder|directory|dir|carpeta)\b|\b(?:folder|directory|carpeta)\s+(?:named|called|llamada)?\s*["“\'*]*([A-Za-z0-9_-]{2,30})',re.I)
# `any-name` folder: the project gave it that name on purpose, so it does not have to be a usual one.
NAMED_FOLDER=re.compile(r'\b(?:in(?:to|side)?|en)\s+(?:the|a|la|una)?\s*(?:(?:folder|directory|carpeta)\s+(?:named|called|llamada)?\s*`([\w./-]{2,40})`|`([\w./-]{2,40})`\s+(?:sub)?(?:folder|directory|carpeta)\b)',re.I)
BESIDE=re.compile(r'(?:next to|beside|alongside|same (?:folder|directory) (?:as|with)|junto (?:a|al)|(?:folder|directory) (?:with|containing|where)|root (?:folder|directory)?\s*of (?:the|this)|(?:project|repo(?:sitory)?|port)(?:\'s)? root)',re.I)
FILENAME=re.compile(r'^(?:\./)?((?:[\w.-]+/){0,3})([\w.\- ()]{1,60}\.(?:'+'|'.join(e for e in EXTENSIONS if e not in ('elf','dol','xex','xbe'))+r'))$',re.I)
DOCS=re.compile(r'^(?:readme|start.?here|steam.?deck|install|setup|how.?to|instructions?|leeme|getting.?started|quick.?start|usage)[\w. -]*(?:\.(?:md|txt|rst))?$',re.I)
MAX_DOC=200_000

# Building from source, or fetching the port itself: not a place for the player's game.
SOURCE=re.compile(r'\b(?:git (?:clone|submodule)|cmake|--config|gitignore|git-?ignored|(?:repository|repo|project|source)(?:\'s)? (?:root|tree|directory|folder)|root of (?:the|this) (?:repo\w*|project|source\w*)|from source|not committed|n64recomp|generate(?:d|s)? (?:the )?(?:code|sources?)|build\.sh|makefile)\b',re.I)
RELEASE=re.compile(r'\b(?:download|descargar?|unzip|grab|get)\b[^.]{0,90}(?:\brelease|\.zip|\.7z|\.tar)',re.I)
# The port has its own way of asking for the file when it opens.
ASKS=re.compile(r'\b(?:choose|select|pick|browse|point (?:it|the \w+) (?:at|to)|import|load|locate|asks? (?:you )?for|prompts? (?:you )?for|drag|elegir|eleg[ií]|seleccionar?)\b[^.;]{0,110}\b(?:rom|iso|xiso|disc|dump|cue|chd|nsp|xci|nup|image|cartridge|copia)\b|\b(?:choose|select|pick|locate|asks? (?:you )?for|elegir|eleg[ií]|seleccionar?)\b[^.;]{0,60}\b(?:game (?:folder|directory|files)\b|carpeta del juego\b)',re.I)

# Where the port keeps its own copy, or its saves: not an instruction.
KEPT=re.compile(r'\b(?:kept|keeps|stored|remembers?|portable\.txt|uninstall\w*|app-private|will be (?:kept|saved)|mount the)\b',re.I)

def sentences(text):
    """Sentences of a document with their line breaks undone; lists and headings stay apart."""
    text=re.sub(r'<!--.*?-->',' ',text,flags=re.S);text=re.sub(r'!\[[^\]]*\]\([^)]*\)',' ',text);text=re.sub(r'\[([^\]]*)\]\([^)]*\)',r'\1',text)
    text=re.sub(r'<[^>\n]{1,200}>',' ',text)
    blocks=re.split(r'\n\s*\n|\n(?=\s*(?:[-*+]|\d+[.)])\s)|\n(?=#)|```[^\n]*',text)
    for block in blocks:
        block=re.sub(r'\s+',' ',block).strip()
        if not block:continue
        yield from (part for part in re.split(r'(?<=[a-z0-9`)*”"][.!?])\s+(?=[A-ZÁÉÍÓÚ*`])',block) if part)

def extensions_in(sentence):
    found=[]
    for match in EXT.finditer(sentence):
        value=next(group for group in match.groups() if group).lower()
        if value not in found:found.append(value)
    for ticked in TICKED.findall(sentence):
        name=FILENAME.match(ticked.strip())
        if name:
            value=name[2].rsplit('.',1)[-1].lower()
            if value not in found:found.append(value)
    # "ROM" is any cartridge dump and "ISO" any disc: the exact extension wins when the sentence also has one.
    return [e for e in found if e!='rom' or len(found)==1]

def clean_folder(value):
    value=value.strip().strip('"“”\'*').replace('\\','/').strip('/').removeprefix('./')
    parts=[p for p in value.split('/') if p]
    if not parts or len(parts)>4 or any(p in ('.','..') or not re.fullmatch(r'[\w. -]+',p) for p in parts):return ''
    if any(p.startswith('.') or p.casefold() in NOT_FOLDERS or p.casefold().startswith('build') for p in parts):return ''
    # Some projects print a placeholder instead of a path.
    if any(p.casefold() in ('path','to','your','folder','game-folder') for p in parts):return ''
    return '/'.join(parts)

def read_sentence(sentence):
    """(score, folder, filename, extensions) described by one sentence, or None."""
    if len(sentence)>600 or not VERB.search(sentence) or SOURCE.search(sentence) or RELEASE.search(sentence) or KEPT.search(sentence):return None
    extensions=extensions_in(sentence)
    if not extensions:return None
    if re.search(r'\b(?:do not|don\'t|never|no se debe|won\'t|not included|cannot|can\'t)\b[^.]{0,40}\b(?:put|place|copy|commit|upload|add|share|provide)\b',sentence,re.I):return None
    folder='';filename='';score=0
    # Several names are regional choices: the player's own file keeps its name.
    names={FILENAME.match(v.strip().replace('\\','/'))[2].casefold() for v in TICKED.findall(sentence) if FILENAME.match(v.strip().replace('\\','/'))}
    for ticked in TICKED.findall(sentence):
        ticked=ticked.strip().replace('\\','/');name=FILENAME.match(ticked)
        if name and NOT_ORIGINALS.match(name[2]):return None
        if name:
            if ' ' not in name[2] and '*' not in name[2] and not re.match(r'(?i)(?:your|my|game|yourgame|rom|name)?[-_.]?(?:rom|iso|game|file)?\.',name[2]) and not filename:filename=name[2]
            candidate=clean_folder(name[1]) if name[1] else ''
        elif ticked.endswith('/') or ticked.casefold().strip('./') in FOLDERS:candidate=clean_folder(ticked)
        elif re.fullmatch(r'[\w.-]+(?:/[\w.-]+)+',ticked) and '.' not in ticked.rsplit('/',1)[-1]:candidate=clean_folder(ticked)
        else:continue
        if candidate and not folder:folder=candidate;score=5
    if not folder:
        match=next((m for m in PATH.finditer(sentence) if clean_folder(m[1]) and m[1].rsplit('/',1)[-1].casefold() in FOLDERS),None)
        if match:folder=clean_folder(match[1]);score=4
    if not folder:
        for match in WORD_FOLDER.finditer(sentence):
            value=next((g for g in match.groups() if g),'')
            if value.casefold() in FOLDERS:folder=clean_folder(value);score=3;break
    if not folder:
        match=NAMED_FOLDER.search(sentence);value=match and clean_folder(match[1] or match[2])
        # Not where settings live, nor where the files of an already extracted game go.
        if value and not re.search(r'config|setting|save|extracted|extra[ií]do',value+' '+sentence,re.I):folder=value;score=4
    if len(names)>1:filename=''
    if not folder and BESIDE.search(sentence):folder='.';score=2
    if not folder:return None
    # A ZIP is an arcade set when it goes in a folder of its own or carries a short set name; otherwise it is a download or a mod.
    if extensions==['zip'] and not (folder!='.' and folder.rsplit('/',1)[-1].casefold() in FOLDERS or re.fullmatch(r'[a-z0-9_]{2,12}\.zip',filename)):return None
    if folder.rsplit('/',1)[-1].casefold() in FOLDERS:score+=1
    return score,folder,filename,extensions

def read_document(text,name='',here=''):
    """Best hint in one document. `here` is the port folder the document itself lives in (original_isos/README.md)."""
    best=None
    for sentence in sentences(text[:MAX_DOC]):
        if here:
            extensions=extensions_in(sentence)
            if extensions and VERB.search(sentence) and re.search(r'\b(?:here|in(?:to)? this (?:folder|directory)|aqu[ií]|esta carpeta)\b',sentence,re.I):
                return {'folder':here,'filename':'','extensions':extensions,'score':9,'source':name,'text':sentence[:300]}
        found=read_sentence(sentence)
        if not found:continue
        score,folder,filename,extensions=found
        if best is None or score>best['score']:best={'folder':folder,'filename':filename,'extensions':extensions,'score':score,'source':name,'text':sentence[:300]}
        elif folder==best['folder']:
            best['extensions']+=[e for e in extensions if e not in best['extensions']]
            if filename and best['filename'] and filename.casefold()!=best['filename'].casefold():best['filename']=''
    return best

def asks_itself(text):
    """The sentence in which a port says it asks for the original on its own, or ''."""
    for sentence in sentences(text[:MAX_DOC]):
        if len(sentence)<=500 and ASKS.search(sentence) and not SOURCE.search(sentence) and not RELEASE.search(sentence):return sentence[:300]
    return ''

def documents(folder):
    """The port's own instructions: its root, and a README inside each folder that could hold originals."""
    folder=pathlib.Path(folder);rows=[]
    try:children=sorted(folder.iterdir())
    except OSError:return rows
    def read(path,here):
        try:
            if path.is_file() and not path.is_symlink() and path.stat().st_size<=2*MAX_DOC:rows.append((path.relative_to(folder).as_posix(),here,path.read_text(encoding='utf-8',errors='replace')))
        except OSError:pass
    for child in children[:400]:
        if child.is_file() and DOCS.match(child.name):read(child,'')
        elif child.is_dir() and not child.is_symlink() and child.name.casefold() in FOLDERS:
            for name in ('README.md','README.txt','readme.txt','LEEME.txt','PUT_ISO_HERE.txt','PUT_ROM_HERE.txt'):read(child/name,child.name)
    return rows

def detect(folder,readme=''):
    """Where this installed port takes its original: {'folder','filename','extensions','source','text'} or None."""
    folder=pathlib.Path(folder);found=[]
    for name,here,text in documents(folder):
        hint=read_document(text,name,here)
        if hint:found.append(hint)
    if readme:
        hint=read_document(readme,'README')
        if hint:found.append({**hint,'score':hint['score']-1})  # the web page may describe a newer version or the source tree
    for hint in found:
        if hint['folder']!='.' and (folder/hint['folder']).is_dir():hint['score']+=3
        elif hint['folder']!='.' and '/' in hint['folder'] and not (folder/hint['folder']).parent.is_dir():hint['score']-=2
    best=max(found,key=lambda h:h['score'],default=None)
    if best:return best
    # No usable text: a folder made for this and nothing in it speaks for itself.
    for name in ('original_isos','isos','iso','roms','rom','baseroms'):
        target=folder/name
        if target.is_dir() and not target.is_symlink():return {'folder':name,'filename':'','extensions':[],'score':1,'source':'','text':''}
    return None

def accepts(hint,path):
    suffix=pathlib.Path(path).suffix.lower().lstrip('.');wanted=set(hint.get('extensions') or ())
    if not wanted or 'rom' in wanted:return suffix in set(EXTENSIONS)-{'zip','elf','dol','xex','xbe'}
    if wanted&{'cue','bin'}:wanted|={'cue','bin'}
    if wanted&{'iso','xiso'}:wanted|={'iso','xiso'}
    if wanted&{'z64','n64','v64'} and not hint.get('filename'):wanted|={'z64','n64','v64'}
    return suffix in wanted

def tracks(path):
    """The files a CUE sheet names, from its own folder only."""
    path=pathlib.Path(path)
    if path.suffix.lower()!='.cue':return []
    names=re.findall(r'^\s*FILE\s+"([^"]+)"',path.read_text(errors='replace'),re.I|re.M)
    return [path.parent/n for n in names if pathlib.PurePath(n).name==n and (path.parent/n).is_file()]

def target_folder(root,hint):
    root=pathlib.Path(root).resolve();target=(root/hint['folder']).resolve()
    if not target.is_relative_to(root):raise ValueError('La carpeta indicada queda fuera del port.')
    return target

def present(root,hint):
    """Original files already in place."""
    try:
        target=target_folder(root,hint)
        if hint.get('filename'):
            path=target/hint['filename'];return [path] if path.is_file() and path.stat().st_size else []
        if hint['folder']=='.' and not hint.get('extensions'):return []
        return [p for p in sorted(target.iterdir()) if p.is_file() and p.stat().st_size and accepts(hint,p)]
    except (OSError,ValueError):return []

def same(first,second):
    try:return os.path.samefile(first,second) or (first.stat().st_size==second.stat().st_size and first.stat().st_mtime_ns==second.stat().st_mtime_ns)
    except OSError:return False

def place(root,hint,source,progress=print,cancel=None):
    """Put the original in the port's folder. On the same drive it is a hard link: instant, and it takes no extra space.
    The source is never changed; an existing different file is never replaced."""
    source=pathlib.Path(source).expanduser().resolve(strict=True)
    if not source.is_file():raise ValueError('Elegir un archivo, no una carpeta.')
    if not accepts(hint,source):raise ValueError('Este port pide un archivo '+', '.join('.'+e for e in hint['extensions'])+'.')
    target=target_folder(root,hint);target.mkdir(parents=True,exist_ok=True)
    # Only a cartridge dump may take the exact name a port looks for: renaming a CUE would break its track list.
    rename=hint.get('filename') if hint.get('filename') and pathlib.Path(hint['filename']).suffix.lower()==source.suffix.lower() and source.suffix.lower()!='.cue' else ''
    placed=[]
    for file in (source,*tracks(source)):
        destination=target/(rename if file==source and rename else file.name)
        if destination.exists() or destination.is_symlink():
            if same(destination,file):placed.append(destination);continue
            raise ValueError('Ya hay otro archivo llamado '+destination.name+' en la carpeta del port. No se sobrescribió.')
        try:os.link(file,destination)
        except OSError:
            size=file.stat().st_size
            if shutil.disk_usage(target).free<size+512*1024**2:raise ValueError(f'No hay espacio para copiar el juego: hacen falta {size/1024**3:.1f} GB libres.')
            copy(file,destination,progress,cancel)
        placed.append(destination)
    return placed

def copy(source,destination,progress=print,cancel=None):
    from .ports import check_cancel
    temporary=destination.with_name(destination.name+'.part');total=max(1,source.stat().st_size);done=0;last=-1
    try:
        with source.open('rb') as reader,temporary.open('wb') as writer:
            while chunk:=reader.read(8*1024**2):
                check_cancel(cancel);writer.write(chunk);done+=len(chunk);percent=done*100//total
                if percent!=last:last=percent;progress(f'Copiando {source.name}: {percent} %')
        shutil.copystat(source,temporary);temporary.replace(destination)
    except BaseException:
        temporary.unlink(missing_ok=True);raise

def carry_over(previous,folder,hint):
    """After an update, bring the originals the player had placed in the old version. Returns how many files moved across."""
    count=0
    for file in present(previous,hint):
        target=target_folder(folder,hint);target.mkdir(parents=True,exist_ok=True)
        for item in (file,*tracks(file)):
            destination=target/item.name
            if destination.exists():continue
            try:os.link(item,destination)
            except OSError:shutil.copy2(item,destination)
            count+=1
    return count
