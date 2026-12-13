"""Import private Windows transfers without reusing a Windows installation or profile."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from .models import Entry, Store, atomic_json

MANIFEST = 'deck-library-transfer.json'
ENTRY_ID = hashlib.sha256(b'deck-library-transfer:orbitals').hexdigest()[:20]
VERSION = re.compile(r'\d{1,5}(?:\.\d{1,5}){2,3}')
SHA256 = re.compile(r'[0-9a-f]{64}')
BLOCK = 4 * 1024**2


def read_bundle(manifest):
    manifest = Path(manifest)
    if manifest.is_dir():
        manifest = manifest / MANIFEST
    if manifest.name != MANIFEST or manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 16384:
        raise ValueError('Seleccionar el archivo deck-library-transfer.json del port exportado.')
    version, parts = validate_manifest(json.loads(manifest.read_text(encoding='utf-8')))
    files = {}
    for key, (name, size, digest) in parts.items():
        source = manifest.parent / name
        if source.is_symlink() or not source.is_file() or source.stat().st_size != size:
            raise ValueError('El paquete está incompleto o el nombre de un archivo no coincide.')
        check_header(source, key)
        files[key] = (source, size, digest)
    return version, files


def validate_manifest(document):
    if not isinstance(document, dict) or document.get('schema') != 1 or document.get('game') != 'orbitals':
        raise ValueError('Este paquete de transferencia no es compatible.')
    version = document.get('version')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('La versión de Liftoff del paquete no es válida.')
    files = {}
    for key in ('app', 'nup'):
        item = document.get(key)
        if not isinstance(item, dict):
            raise ValueError('Faltan archivos en el paquete de transferencia.')
        digest, size = item.get('sha256'), item.get('bytes')
        if not isinstance(digest, str) or not SHA256.fullmatch(digest) or type(size) is not int or not 20 <= size <= 64 * 1024**3:
            raise ValueError('El tamaño o SHA-256 del archivo no es válido.')
        name = f'liftoff-{version}-{digest[:16]}.AppImage' if key == 'app' else f'orbitals-{digest[:16]}.nup'
        if item.get('file') != name:
            raise ValueError('El paquete está incompleto o el nombre de un archivo no coincide.')
        files[key] = (name, size, digest)
    return version, files


def check_header(source, key):
    with source.open('rb') as handle:
        header = handle.read(20)
    if key == 'app' and not (header.startswith(b'\x7fELF\x02\x01') and header[8:11] == b'AI\x02' and header[18:20] == b'\x3e\0'):
        raise ValueError('El archivo de Liftoff no es un AppImage x86-64.')
    if key == 'nup' and not header.startswith(b'NUP\x01'):
        raise ValueError('El original de Orbitals debe ser un archivo NUP v1.')


def copy_verified(source, target, size, expected, report):
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError('La ubicación de destino no es un archivo normal.')
    existing = target.exists()
    temporary = None
    digest = hashlib.sha256()
    total = 0
    try:
        if existing:
            with target.open('rb') as data:
                for block in iter(lambda: data.read(BLOCK), b''):
                    total += len(block)
                    digest.update(block)
                    report(total)
        else:
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.'+target.name, suffix='.part', delete=False) as out:
                temporary = Path(out.name)
                with source.open('rb') as data:
                    for block in iter(lambda: data.read(BLOCK), b''):
                        total += len(block)
                        digest.update(block)
                        out.write(block)
                        report(total)
        if total != size or digest.hexdigest() != expected:
            raise ValueError('El SHA-256 no coincide. Revisar la copia de transferencia.')
        if temporary:
            os.link(temporary, target)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def transfer_destination(store):
    destination = store.root.resolve() / 'transfers' / 'orbitals'
    profile = destination / 'profile'
    for folder in (destination.parent, destination, profile):
        if folder.is_symlink():
            raise ValueError('La carpeta de transferencia local contiene un enlace.')
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return destination


def previous_entry(store, version):
    previous = next((entry for entry in store.load() if entry.id == ENTRY_ID), None)
    old_version = (previous.metadata.get('version') or '') if previous else ''
    if VERSION.fullmatch(old_version) and tuple(map(int, version.split('.'))) < tuple(map(int, old_version.split('.'))):
        raise ValueError('Deck Library ya tiene una versión de Liftoff más nueva.')
    return previous


def import_bundle(manifest, store=None, progress=lambda done, total: None):
    store = store or Store()
    version, files = read_bundle(manifest)
    destination = transfer_destination(store)
    previous_entry(store, version)
    total = sum(item[1] for item in files.values())
    free = shutil.disk_usage(destination).free
    required = sum(size for source, size, _ in files.values() if not (destination / source.name).exists())
    if free < required:
        raise ValueError('No hay suficiente espacio libre para importar Orbitals.')
    done, last = 0, 0.0
    for source, size, digest in files.values():
        def report(copied):
            nonlocal last
            now = time.monotonic()
            if now - last >= .25 or copied == size:
                progress(done + copied, total)
                last = now
        copy_verified(source, destination / source.name, size, digest, report)
        done += size

    return register_bundle(store, version, destination / files['app'][0].name, destination / files['nup'][0].name)


def register_bundle(store, version, executable, original, profile=None):
    previous = previous_entry(store, version)
    destination = executable.parent
    profile = profile or destination / 'profile'
    executable.chmod(0o700)
    config = profile / 'launcher.json'
    if config.is_symlink():
        raise ValueError('El perfil local de Liftoff contiene un enlace.')
    settings = json.loads(config.read_text(encoding='utf-8')) if config.exists() else {}
    if not isinstance(settings, dict):
        raise ValueError('El perfil local de Liftoff no se pudo leer.')
    defaults = {'profiles':{},'active':None,'install':'','issues':'https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues'}
    previous_source = settings.get('source')
    if not previous_source or Path(previous_source).parent == destination or (previous and previous.source and Path(previous_source).parent==Path(previous.source).parent):
        if previous_source != str(original):
            settings.update(source=str(original), source_kind='nup')
            atomic_json(config, {**defaults, **settings})
    entry = Entry('Orbitals · Liftoff', [str(executable), '--appimage-extract-and-run', '--data-dir', str(profile)],
                  id=ENTRY_ID, kind='port', platform='Linux', source=str(executable), cwd=str(destination),
                  mods=False, metadata={'deck_transfer':'orbitals','version':version})
    if previous:
        entry.name = previous.name
        entry.icon = previous.icon
        entry.cover = previous.cover
        entry.game_id = previous.game_id
        entry.metadata = {**previous.metadata, **entry.metadata}
    store.merge([entry])
    return entry
