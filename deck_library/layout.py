"""One tidy folder for what Deck Library creates: ~/DeckLibrary/{sync,ports,roms,partidas,bios,configuraciones,mods,texturas,themes,emuladores,switch,iso}.

Existing installations keep working: a ~/ports folder that already has content stays the ports folder, and EmuDeck's ROM/BIOS/saves
folders are auto-detected and reused when present. The mirror folders here match Deckstop's TodoJuegos layout 1:1."""
import pathlib

NAME='DeckLibrary'
SUBFOLDERS=('sync','ports','roms','partidas','bios','configuraciones','mods','texturas','themes','emuladores','switch','iso')
SYNC_SUBFOLDERS=('roms','partidas','bios','ports','configuraciones','mods','texturas','themes')

def root(home=None):return pathlib.Path(home or pathlib.Path.home())/NAME

def folder(kind,home=None):
    if kind not in SUBFOLDERS:raise ValueError('Carpeta desconocida.')
    return root(home)/kind

def sync_root(home=None):
    return folder('sync',home)

def ensure(home=None):
    """Create the folder and its subfolders (including ~/DeckLibrary/sync mirror structure). Never raises on read-only home."""
    try:
        for kind in SUBFOLDERS:folder(kind,home).mkdir(parents=True,exist_ok=True)
        sroot=sync_root(home)
        for sub in SYNC_SUBFOLDERS:
            (sroot/sub).mkdir(parents=True,exist_ok=True)
    except OSError:return False
    return True

def legacy_ports_in_use(home=None):
    """True when ~/ports already holds installations from before this folder existed."""
    legacy=pathlib.Path(home or pathlib.Path.home())/'ports'
    try:return legacy.is_dir() and not legacy.is_symlink() and any(legacy.iterdir())
    except OSError:return False

def ports_folder(home=None):
    """Where ports are installed: the old ~/ports when it is in use, otherwise ~/DeckLibrary/ports."""
    return pathlib.Path(home or pathlib.Path.home())/'ports' if legacy_ports_in_use(home) else folder('ports',home)

def display_ports(home=None):
    """The ports folder as it is shown to people."""
    return '~/ports' if legacy_ports_in_use(home) else '~/'+NAME+'/ports'
