"""Coordinate saves around a game opened from Deck Library, including its Steam shortcut."""
import fcntl
from pathlib import Path
import re
import time
from uuid import uuid4

from . import sync_folders
from .models import atomic_json

ALIAS=re.compile(r'ds-[a-f0-9]{20}')
REQUEST=re.compile(r'[a-f0-9]{32}')


def state_dir(store):
    path=store.root/'deckstop-sync'
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    return path


def active(store):
    directory=state_dir(store)
    games=[]
    for lock in directory.glob('ds-*.lock'):
        name=lock.stem
        if not ALIAS.fullmatch(name):continue
        with lock.open('a') as handle:
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:games.append(name)
    return games


def collect(store):
    import json
    directory=state_dir(store)
    (directory/'pc-online').touch()
    requests=[]
    for file in directory.glob('request-*.json'):
        if not REQUEST.fullmatch(file.stem.removeprefix('request-')):continue
        try:
            request=json.loads(file.read_text())
            if time.time()-request['time']>40:
                file.unlink(missing_ok=True)
                continue
            if ALIAS.fullmatch(request.get('folder','')):requests.append(request)
        except (OSError,ValueError,KeyError,TypeError):continue
        if len(requests)>=12:break
    return requests


def complete(store,request,ok):
    if not isinstance(request,str) or not REQUEST.fullmatch(request):raise ValueError('La solicitud de sincronización no es válida.')
    directory=state_dir(store)
    pending=directory/('request-'+request+'.json')
    if pending.is_file():
        atomic_json(directory/('reply-'+request+'.json'),{'ok':ok is True})
        pending.unlink(missing_ok=True)
    return {}


def launch(entry,store,runner):
    alias=entry.metadata.get('deckstop_sync_alias','')
    if not ALIAS.fullmatch(alias) or alias not in sync_folders.folders(store):
        return runner(entry,store)
    directory=state_dir(store)
    seen=directory/'pc-online'
    if seen.is_file() and time.time()-seen.stat().st_mtime<16:
        request=uuid4().hex
        pending=directory/('request-'+request+'.json')
        reply=directory/('reply-'+request+'.json')
        atomic_json(pending,{'folder':alias,'request':request,'time':time.time()})
        try:
            deadline=time.monotonic()+18
            while time.monotonic()<deadline and not reply.is_file():time.sleep(.15)
        finally:
            pending.unlink(missing_ok=True)
            reply.unlink(missing_ok=True)
    with (directory/(alias+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return runner(entry,store)
