"""Portable data for the active Orbitals Liftoff profile."""
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import time

from .models import atomic_json
from .pc_transfer import transfer_destination

SETTINGS = ('fps', 'fps_counter', 'button_layout')
SAVES = ('AutoSave','ProfileSave','OrbInputUserSettings','SharedGameSettings')
MAX_FILE = 1024**2


def active_profile(store):
    root = transfer_destination(store) / 'profile'
    config = root / 'launcher.json'
    if not config.is_file() or config.is_symlink():
        raise ValueError('Abrir primero Orbitals en este equipo.')
    profile = json.loads(config.read_text(encoding='utf-8'))
    active = profile.get('active')
    if not isinstance(active,str) or not re.fullmatch(r'[a-f0-9]{32}',active) or active not in profile.get('profiles',{}):
        raise ValueError('Abrir primero Orbitals en este equipo.')
    folder = root / 'profiles' / active
    if folder.is_symlink() or folder.parent.is_symlink() or (folder/'save').is_symlink():
        raise ValueError('El perfil local de Liftoff contiene un enlace.')
    return config, profile, folder


def portable_setting(key, value):
    return key in SETTINGS and (type(value) in (int,bool) or isinstance(value,str) and len(value)<=80)


def snapshot(store, kind):
    _,profile,folder = active_profile(store)
    if kind=='configs':
        values=profile['profiles'][profile['active']].get('settings',{})
        return {key:value for key,value in values.items() if portable_setting(key,value)}
    if kind!='saves':
        raise ValueError('Tipo de sincronización no admitido.')
    result={}
    for name in SAVES:
        save=folder/'save'/name
        if save.is_file() and not save.is_symlink() and save.stat().st_size<=MAX_FILE:
            result[name]=base64.b64encode(save.read_bytes()).decode('ascii')
    return result


def revision(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def apply_snapshot(store, kind, incoming, expected):
    current=snapshot(store,kind)
    if revision(current)!=expected:
        raise ValueError('El destino cambió durante la sincronización.')
    if not isinstance(incoming,dict) or not incoming:
        raise ValueError('El origen no tiene datos para sincronizar.')
    config, profile, folder=active_profile(store)
    backup=folder/'sync-backups'/str(time.time_ns())
    if kind=='configs':
        if any(not portable_setting(key,value) for key,value in incoming.items()):
            raise ValueError('Los ajustes de sincronización no son válidos.')
        backup.mkdir(parents=True,mode=0o700)
        shutil.copyfile(config,backup/'launcher.json')
        settings=profile['profiles'][profile['active']].setdefault('settings',{})
        settings.update(incoming)
        atomic_json(config,profile)
    else:
        if any(key not in SAVES or not isinstance(value,str) or len(value)>MAX_FILE*2 for key,value in incoming.items()):
            raise ValueError('Los datos de guardado no son válidos.')
        decoded={key:base64.b64decode(value,validate=True) for key,value in incoming.items()}
        if any(len(value)>MAX_FILE for value in decoded.values()):
            raise ValueError('Los datos de guardado no son válidos.')
        dest=folder/'save'
        dest.mkdir(parents=True,exist_ok=True)
        backup.mkdir(parents=True,mode=0o700)
        for name,data in decoded.items():
            target=dest/name
            if target.is_symlink():
                raise ValueError('El perfil local de Liftoff contiene un enlace.')
            if target.is_file():
                shutil.copyfile(target,backup/name)
            stage=backup/('.'+name+'.new')
            stage.write_bytes(data)
            stage.replace(target)
    return {'updated':len(incoming)}
