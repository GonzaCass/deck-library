"""The earlier versions an update sets aside. Only the last one that worked is worth its space; the rest are removed on their own."""
import json,os,pathlib,re,shutil
from . import ports
from .port_packages import SAVES,SAVE_FILES

STAMP=re.compile(r'-\d{8}T\d{6}$')
LEFTOVER=re.compile(r'-\d{8}T\d{6}-(?:borrar|incompleta)$')
ORIGINALS=re.compile(r'\.(?:iso|chd|cue|rvz|wbfs|gcm|ciso|cso|nsp|nsz|xci|xcz|nup|z64|n64|v64|sfc|smc|nes|gb|gbc|gba|nds|3ds|cci|cia|wud|wux|wua|pkg|gdi|cdi|xex)$',re.I)
DISC_SIZE=100<<20  # a .bin this big is a disc image
NOT_SEARCHED={'_deps','CMakeFiles','node_modules','squashfs-root'}

def receipt(folder):
    try:value=json.loads((folder/'.deck-library-port.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
    return value if isinstance(value,dict) else {}

def playable(record):return bool(record.get('configured')) if record.get('setup') else True

def players(folder):
    """Everything in a version that could be the player's progress or their own copy of a game, as paths inside it."""
    folder=pathlib.Path(folder);places={pathlib.PurePath(name).as_posix().casefold() for name in SAVES}
    for directory,folders,names in os.walk(folder):
        here=pathlib.Path(directory).relative_to(folder)
        folders[:]=[n for n in folders if n not in NOT_SEARCHED]
        inside=any(p.as_posix().casefold() in places for p in (here,*here.parents) if p.parts)
        for name in names:
            relative=here/name
            if inside or SAVE_FILES.search(name) or ORIGINALS.search(name) or relative.as_posix().casefold() in places or name.lower().endswith('.bin') and (folder/relative).stat().st_size>=DISC_SIZE:yield relative

def kept_elsewhere(old,others):
    """Whether each of the player's files in a version is also in another one, the same or continued since."""
    def safe(relative):
        mine=old/relative
        if mine.is_symlink():return False
        for other in others:
            theirs=other/relative
            if not theirs.is_file() or theirs.is_symlink():continue
            here,there=mine.stat(),theirs.stat();same=here.st_size==there.st_size;game=ORIGINALS.search(mine.name) or here.st_size>=DISC_SIZE
            if not game and there.st_mtime>here.st_mtime:return True
            # A copy keeps the date, so a whole disc does not have to be read again.
            if same and (game and int(here.st_mtime)==int(there.st_mtime) or ports.sha256_file(theirs)==ports.sha256_file(mine)):return True
        return False
    return all(safe(relative) for relative in players(old))

def removable(record,home=None,used=()):
    """The earlier versions of one port that can go. Nothing is offered unless the installed one is ready to play."""
    if record.get('external_install') or not playable(record):return []
    try:folder=ports.folder_for(record,home)
    except ValueError:return []
    if not receipt(folder) or record.get('executable') and not (folder/record['executable']).is_file():return []
    root=folder.parent/'.deck-library-replaced'
    if root.is_symlink() or not root.is_dir():return []
    mine=[p for p in root.iterdir() if p.name.startswith(folder.name+'-') and p.is_dir() and not p.is_symlink()]
    gone=[p for p in mine if LEFTOVER.fullmatch(p.name[len(folder.name):])]
    rows=sorted((p for p in mine if STAMP.fullmatch(p.name[len(folder.name):]) and str(receipt(p).get('repository','')).casefold()==record['repository'].casefold()),key=lambda p:p.name,reverse=True)
    last=next((p for p in rows if playable(receipt(p))),None);others=[folder,*([last] if last else [])]
    for row in rows:
        if row==last or any(str(row)+os.sep in text+os.sep for text in used):continue
        try:
            if kept_elsewhere(row,others):gone.append(row)
        except OSError:continue
    return gone

def tidy(store,repository='',home=None,progress=None):
    """Remove the earlier versions that are no longer needed, of one port or of all. Returns how many went."""
    from .port_removal import in_use
    saved=ports.records(store);count=0
    used=[text for entry in store.load() for text in (str(entry.source or ''),str(entry.cwd or ''),str(entry.cover or ''),*map(str,entry.command or []))]
    used+=[str(path) for record in saved.values() for path in (record.get('inputs') or {}).values()]
    for name,record in saved.items():
        if repository and name.casefold()!=repository.casefold():continue
        rows=removable(record,home,used)
        if not rows or in_use(rows):continue
        if progress:progress('Borrando las versiones viejas del port')
        for row in rows:
            target=row
            try:
                # Renamed first: one cut short is recognised, and finished, the next time.
                if STAMP.search(row.name):target=row.with_name(row.name+'-borrar');row.rename(target)
                shutil.rmtree(target);count+=1
            except OSError:continue
    return count
