"""Ports that each person builds from their own copy: getting the project, what to type, and finding the finished game.

Nothing here runs a project's code. The commands are the ones its own documentation gives for Ubuntu; SteamOS has no compiler,
so they are typed inside a separate Ubuntu (Distrobox, which SteamOS includes) that shares the home folder."""
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile

from . import ports
from .runtime import clean_environment

SYSTEM = '24.04'
# system: the Ubuntu it needs, when it is not that one. packages: for apt. run: the commands, where {game} is the person's file and {games} its folder. out: where the game ends up.
GUIDES = {
    'clearmoon247/kyujo-trilogy': {
        'packages': 'build-essential git clang lld llvm cmake ninja-build make python3 python3-venv python3-pil curl unzip patch squashfs-tools libsdl2-dev binutils-mips-linux-gnu',
        'run': ['./build-linux.sh --roms "{games}"'], 'types': ['z64', 'n64', 'v64'], 'out': ['dist/KyujoTrilogy-Linux/KyujoTrilogy', 'dist/*.AppImage']},
    'cblock85/goldeneye64recomp': {
        'packages': 'build-essential git cmake ninja-build clang lld python3 libsdl2-dev libfreetype-dev libgtk-3-dev xdelta3',
        'run': ['cp "{game}" baserom.u.z64', './build_linux.sh'], 'types': ['z64', 'n64', 'v64'], 'out': []},
    'sm64pc/sm64ex': {
        'packages': 'build-essential bsdmainutils git python3 libglew-dev libsdl2-dev',
        'run': ['cp "{game}" baserom.us.z64', 'make'], 'types': ['z64'], 'out': ['build/us_pc/sm64.us.f3dex2e']},
    'phoboslab/wipeout-rewrite': {
        'packages': 'build-essential libglew-dev libsdl2-dev', 'run': ['make sdl'], 'types': [], 'out': ['wipegame'],
        'note': 'Antes de abrirlo, copiar los datos propios del juego en la carpeta «wipeout» del proyecto.'},
    'yyozcan/tobiichi-port': {
        'system': '26.04', 'packages': 'build-essential cmake ninja-build python3 git libgl-dev libx11-dev libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libxkbcommon-dev libwayland-dev libasound2-dev qt6-base-dev qt6-declarative-dev qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-dialogs qml6-module-qtquick-effects qml6-module-qtquick-shapes qml6-module-qtquick-particles qml6-module-qtcore',
        'run': ['./instalar.sh "{game}"'], 'types': ['iso'], 'out': ['run_gow.sh', 'launcher/build/tobiichi-launcher']},
    'thebradshaw/excite-truck-pc': {
        'packages': 'git cmake ninja-build clang python3 curl dotnet-sdk-8.0',
        'run': ['scripts/build-launcher.sh', 'scripts/build-linux.sh "{game}"'], 'types': ['wbfs', 'iso', 'rvz'], 'out': ['ExcitePC/ExcitePC']},
    'wnbdev/alter-echo-recomp': {
        'packages': 'build-essential python3 python3-venv git cmake ninja-build pkg-config curl libsdl2-dev libepoxy-dev libssl-dev libvkd3d-utils1',
        'run': ['./setup-linux.sh "{game}"'], 'types': ['iso'], 'out': ['run-linux.sh']},
}
SKIPPED = {'.git', '.venv', 'venv', 'node_modules', 'CMakeFiles', 'third_party', 'thirdparty', 'external', 'externals', 'extern', 'tools', 'toolchain', 'scripts', 'deps', 'vendor', '_deps', 'include', 'lib', 'lib64', 'docs', 'tests'}
NOT_THE_GAME = re.compile(r'build|setup|install|instalar|configure|compil|test|recomp(?:iler)?$|extract|convert|clean|format|update|uninstall|package|crash|helper|^(?:cmake|ninja|cargo|python\d*|clang|a\.out)', re.I)
STARTER = re.compile(r'^(?:run|play|start|launch|jugar)', re.I)


def guide(repository: str) -> dict:
    return GUIDES.get(repository.casefold(), {})


def folder(item: dict) -> pathlib.Path:
    """Where the project is downloaded, next to the other ports."""
    return ports.ports_root() / item['folder']


def _quoted(path: str) -> str:
    """A path as it goes between double quotes in a shell."""
    return re.sub(r'([\\"$`])', r'\\\1', path)


def commands(repository: str, project, game: str = '') -> str:
    """What to type, with this Deck's own paths."""
    value = guide(repository)
    if not value:
        return ''
    run = [line.replace('{games}', _quoted(str(pathlib.PurePosixPath(game).parent))).replace('{game}', _quoted(game)) for line in value['run']]
    steps = [f'cd "{_quoted(str(project))}"', 'sudo apt update', 'sudo apt install -y ' + value['packages'], *run]
    system = value.get('system', SYSTEM)
    box = 'compilar-' + system.replace('.', '')
    return (f'distrobox create -Y -n {box} -i docker.io/library/ubuntu:{system}\n'
            f'distrobox enter {box} -- bash -c ' + shlex.quote('\n' + ' &&\n'.join(steps) + '\n'))


def download(item: dict, progress, cancel=None):
    """Clone the project with its submodules. A copy that was cut short never takes the final name."""
    target = folder(item)
    if target.exists():
        raise ValueError('La carpeta ' + target.name + ' ya existe en ' + str(target.parent) + '.')
    if not shutil.which('git'):
        raise ValueError('No se encuentra git en este sistema.')
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name('.' + target.name + '-descarga')
    shutil.rmtree(partial, ignore_errors=True)
    progress('Descargando el proyecto…')
    env = {**clean_environment(), 'GIT_TERMINAL_PROMPT': '0'}
    try:
        # Its messages wait in a file instead of a pipe that could fill up.
        with tempfile.TemporaryFile('w+', encoding='utf-8', errors='replace') as said:
            process = subprocess.Popen(['git', 'clone', '--quiet', '--depth', '1', '--recurse-submodules', '--shallow-submodules', '--', 'https://github.com/' + item['repository'] + '.git', str(partial)],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said, env=env)
            try:
                while True:
                    try:
                        code = process.wait(1)
                        break
                    except subprocess.TimeoutExpired:
                        ports.check_cancel(cancel)
            except BaseException:
                process.kill()
                process.wait()
                raise
            if code:
                said.seek(0)
                raise ValueError('No se pudo descargar el proyecto. ' + ' '.join(said.read().split())[-300:])
        partial.rename(target)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    return target


def terminal(project):
    if not shutil.which('konsole'):
        raise ValueError('No se encuentra la terminal. Abrirla desde el modo Escritorio.')
    subprocess.Popen(['konsole', '--workdir', str(project)], env=clean_environment(), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def built(repository: str, project, limit: int = 4) -> list[pathlib.Path]:
    """The finished game inside the project's folder, best guess first. Build scripts and tools are left out."""
    root = pathlib.Path(project)
    if not root.is_dir():
        return []
    found = [p for pattern in guide(repository).get('out', []) for p in sorted(root.glob(pattern)) if p.is_file()]
    ranked = []
    words = [w for w in re.split(r'[^a-z0-9]+', repository.split('/')[-1].lower()) if len(w) > 2]
    for here, folders, names in os.walk(root):
        depth = len(pathlib.Path(here).relative_to(root).parts)
        folders[:] = [] if depth >= 5 else [d for d in folders if d not in SKIPPED and not d.startswith('.')]
        for name in names:
            path = pathlib.Path(here, name)
            low, script = name.lower(), name.lower().endswith('.sh')
            if NOT_THE_GAME.search(path.stem) or re.search(r'\.so(\.|$)|\.(o|a|ko|debug)$', low) or script and not STARTER.search(name):
                continue
            if path.is_symlink() or not (script or low.endswith('.appimage') or '.' not in name and ports.is_elf(path)):
                continue
            ranked.append((-sum(w in low for w in words), not low.endswith('.appimage'), script, depth, str(path)))
    found += [pathlib.Path(row[-1]) for row in sorted(ranked)]
    return list(dict.fromkeys(found))[:limit]


def add(item: dict, store, executable, project=None):
    """Add a finished game to the library. Its files stay where they are and are never deleted with it."""
    from . import port_locations
    from .models import atomic_json
    path = pathlib.Path(executable).expanduser().resolve()
    if not path.is_file():
        raise ValueError('No se encuentra: ' + str(path))
    project = pathlib.Path(project).resolve() if project else None
    where = project if project and project.is_dir() and path.is_relative_to(project) else path.parent
    if path.suffix.lower() != '.exe' and not os.access(path, os.X_OK):
        path.chmod(path.stat().st_mode | 0o111)
    entry = port_locations.link(item['repository'], where, store, item=item, executable=path)
    saved = ports.records(store)
    saved[item['repository']]['built'] = True  # its files were given while building it
    atomic_json(store.root / 'ports.json', saved)
    return entry
