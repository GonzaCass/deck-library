
"""Receive a single archive from the paired Deckstop and publish it as a folder."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

MAX_BYTES=4*1024**3
MAX_ENTRIES=10000

def inbox():
    root=Path.home()/'DeckLibrary'/'Recibidos-de-Deckstop'
    for folder in (root.parent,root):
        if folder.is_symlink():
            raise ValueError('La carpeta de recepción contiene un enlace.')
        folder.mkdir(exist_ok=True,mode=0o700)
    return root

def list_received():
    root=Path.home()/'DeckLibrary'/'Recibidos-de-Deckstop'
    if root.parent.is_symlink() or not root.is_dir() or root.is_symlink():
        return []
    return sorted((p.name for p in root.iterdir() if not p.name.startswith('.') and not p.is_symlink() and p.is_dir()),key=str.casefold)[:100]

def same_contents(current,payload,members):
    if not current.is_dir() or current.resolve()!=current:return False
    for member in members:
        if member.is_dir():continue
        old=current/member.filename
        if old.resolve()!=old or not old.is_file() or old.stat().st_size!=member.file_size:return False
        with old.open('rb') as first,(payload/member.filename).open('rb') as second:
            if hashlib.file_digest(first,'sha256').digest()!=hashlib.file_digest(second,'sha256').digest():return False
    return True


def receive(label,length,stream,*,root=None,maximum=MAX_BYTES,validate=None,reuse=False):
    if not re.fullmatch(r'[\w ().-]{1,80}',label) or label.startswith(('.', ' ')) or label.endswith(('.', ' ')):
        raise ValueError('El nombre de la carpeta no es válido.')
    if not 0<length<=maximum+16*1024**2:
        raise ValueError('La carpeta supera el límite de transferencia.')
    root=root or inbox()
    if shutil.disk_usage(root).free<length:
        raise ValueError('No hay espacio suficiente en la Steam Deck.')
    with tempfile.TemporaryDirectory(dir=root,prefix='.transferencia-') as temp:
        staging=Path(temp)
        archive=staging/'carpeta.zip'
        with archive.open('xb') as f:
            pending=length
            while pending:
                chunk=stream.read(min(pending,1024**2))
                if not chunk:
                    raise ValueError('La carpeta llegó incompleta.')
                f.write(chunk)
                pending-=len(chunk)
        payload=staging/'archivos'
        payload.mkdir()
        try:
            with ZipFile(archive) as zip_file:
                members=zip_file.infolist()
                size=sum(m.file_size for m in members)
                if len(members)>MAX_ENTRIES or size>maximum:
                    raise ValueError('La carpeta supera el límite de transferencia.')
                if shutil.disk_usage(root).free<size:
                    raise ValueError('No hay espacio suficiente en la Steam Deck.')
                names=set()
                for member in members:
                    name=member.filename.rstrip('/')
                    parts=name.split('/')
                    kind=stat.S_IFMT(member.external_attr>>16)
                    if (not name or len(name)>240 or len(parts)>24 or any(p in ('','.','..') for p in parts)
                        or '\\' in name or ':' in name or '\x00' in name or name.casefold() in names
                        or kind not in (0,stat.S_IFDIR,stat.S_IFREG)):
                        raise ValueError('El ZIP contiene una ruta de archivo incompatible.')
                    names.add(name.casefold())
                    destination=payload.joinpath(*PurePosixPath(name).parts)
                    destination.parent.mkdir(parents=True,exist_ok=True)
                    if member.is_dir():
                        destination.mkdir(exist_ok=True)
                    else:
                        with zip_file.open(member) as source,destination.open('xb') as target:
                            shutil.copyfileobj(source,target,length=1024**2)
        except BadZipFile as error:
            raise ValueError('No se pudo verificar el archivo ZIP recibido.') from error
        target=root/label
        if validate:validate(payload)
        files=sum(not m.is_dir() for m in members)
        if target.exists() or target.is_symlink():
            if reuse and same_contents(target,payload,members):return {'folder':str(target),'files':files}
            target=root/(label+'-'+uuid4().hex[:8])
        payload.rename(target)
        return {'folder':str(target),'files':files}
