"""Explicitly shared local folders for portable save and configuration files."""
import base64
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from uuid import uuid4

from .models import atomic_json

SAVE_TYPES={'.sav','.sav2','.srm','.dsv','.mcr','.mcd','.ps2','.dat','.bin','.mem','.eep','.fla','.sra','.rtc','.gci','.gcp','.gme','.raw','.sps','.psv','.mcs'}
TYPES=SAVE_TYPES|{'.state','.ini','.cfg','.json','.toml','.yaml','.yml','.xml'}
BAD=re.compile(r'token|password|secret|credential'
               r'|prod[._\x20-]?keys|title[._\x20-]?keys|^keys$|^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:[.]|$)',re.I)
MAX_FILE=16*1024**2
MAX_TOTAL=2*MAX_FILE
MAX_FILES=100


def alias(name):
    if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,59}',name.strip()):
        raise ValueError('Usar un identificador con letras, números o guiones.')
    return name.strip().lower()


def folders(store):
    index=store.root/'sync-folders.json'
    return json.loads(index.read_text(encoding='utf-8')) if index.is_file() else {}


def scopes(store):
    index=store.root/'sync-scopes.json'
    return json.loads(index.read_text(encoding='utf-8')) if index.is_file() else {}


def register(store,name,selected=None,scope=None):
    key=alias(name)
    entries=folders(store)
    if selected is None:
        entries.pop(key,None)
    else:
        folder=Path(selected)
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError('Elegir una carpeta específica de partidas o configuraciones.')
        folder=folder.resolve()
        home=Path.home().resolve()
        state=store.root.resolve()
        if folder==home or folder==Path('/') or folder.is_relative_to(state) or state.is_relative_to(folder):
            raise ValueError('Elegir una carpeta específica de partidas o configuraciones.')
        if not any(folder.is_relative_to(base) and folder!=base for base in (home,Path('/run/media'),Path('/mnt'))):
            raise ValueError('Elegir una carpeta específica de partidas o configuraciones.')
        if key not in entries and len(entries)>=100:
            raise ValueError('Se admiten hasta 100 carpetas de sincronización.')
        entries[key]=str(folder)
    atomic_json(store.root/'sync-folders.json',entries)
    if scope is not None or selected is None:
        data=scopes(store)
        if selected is None:data.pop(key,None)
        else:data[key]=scope
        atomic_json(store.root/'sync-scopes.json',data)


def directory(store,name):
    entry=folders(store).get(alias(name))
    if not entry:
        raise ValueError('Configurar la misma carpeta de sincronización en ambos equipos.')
    folder=Path(entry)
    if not folder.is_dir() or folder.resolve()!=folder:
        raise ValueError('La carpeta de sincronización cambió de ubicación.')
    return folder


def valid(name):
    if not isinstance(name,str) or len(name)>240:
        return False
    parts=name.split('/')
    return len(parts)<=8 and PurePosixPath(name).suffix.lower() in TYPES and all(
        0<len(part)<=100 and not part.startswith('.') and not part.endswith(('.', ' ')) and not BAD.search(part) and
        all(c.isalnum() or c in " _().-[]!,+&'@#" for c in part) for part in parts)


def matches(name,scope):
    if not valid(name):return False
    if not scope:return True
    filename=PurePosixPath(name)
    extension=filename.suffix.lower()
    if scope['mode']=='port':return extension!='.state'
    return extension in SAVE_TYPES and (scope['mode']=='folder' or filename.stem.lower()==scope['stem'].lower())


def snapshot(store,name):
    root=directory(store,name)
    scope=scopes(store).get(alias(name))
    result={}
    total=0
    def visit(folder,depth):
        nonlocal total
        if depth>=8:return
        for file in folder.iterdir():
            if file.name.startswith('.') or file.is_symlink():continue
            if file.is_dir():
                visit(file,depth+1)
                continue
            rel=file.relative_to(root).as_posix()
            if not file.is_file() or not matches(rel,scope):continue
            size=file.stat().st_size
            total+=size
            if size>MAX_FILE or total>MAX_TOTAL or len(result)>=MAX_FILES:
                raise ValueError('La carpeta supera el límite de sincronización.')
            result[rel]=base64.b64encode(file.read_bytes()).decode('ascii')
    visit(root,0)
    return result


def apply(store,name,incoming,expected,revision):
    if revision(snapshot(store,name))!=expected:
        raise ValueError('El destino cambió durante la sincronización.')
    if not isinstance(incoming,dict) or not incoming or len(incoming)>MAX_FILES:
        raise ValueError('El origen no tiene archivos admitidos o supera el límite.')
    root=directory(store,name)
    scope=scopes(store).get(alias(name))
    backup=store.root/'sync-backups'/uuid4().hex
    total=0
    seen=set()
    files=[]
    for key,value in incoming.items():
        if not matches(key,scope) or key.casefold() in seen or not isinstance(value,str) or len(value)>MAX_FILE*2:
            raise ValueError('Los archivos de sincronización no son válidos.')
        seen.add(key.casefold())
        data=base64.b64decode(value,validate=True)
        total+=len(data)
        if len(data)>MAX_FILE or total>MAX_TOTAL:
            raise ValueError('La carpeta supera el límite de sincronización.')
        target=root.joinpath(*key.split('/'))
        if target.resolve()!=target or (target.exists() and not target.is_file()):
            raise ValueError('El destino no es un archivo válido.')
        files.append((key,data,target))
    copied=[]
    try:
        for key,data,target in files:
            previous=backup/key
            existed=target.exists()
            if existed:
                previous.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(target,previous)
            target.parent.mkdir(parents=True,exist_ok=True)
            pending=None
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
                    pending=Path(tmp.name)
                    tmp.write(data)
                pending.replace(target)
            finally:
                if pending:pending.unlink(missing_ok=True)
            copied.append((target,previous,existed))
    except OSError:
        for target,previous,existed in reversed(copied):
            if existed:shutil.copyfile(previous,target)
            else:target.unlink(missing_ok=True)
        raise
    return {'updated':len(files)}
