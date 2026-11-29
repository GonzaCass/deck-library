"""Deck Library's own shortcuts: desktop icon and task-manager pin, offered on first run and from Settings.

The Steam shortcut is handled by `library_app` and the regular queue; this module only touches files that belong to
Deck Library (its .desktop entries) and the launcher list of Plasma's task manager.
"""
import json,pathlib,re,shutil,subprocess

MENU_ID='deck-library.desktop'
LAUNCHER='applications:'+MENU_ID
DESKTOP_NAME='Deck Library.desktop'
TASK_APPLETS=('org.kde.plasma.icontasks','org.kde.plasma.taskmanager')


def _quoted(value):
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('`','\\`').replace('%','%%')+'"'


def entry_text(app_dir):
    return ('[Desktop Entry]\nType=Application\nName=Deck Library\nComment=Agregar ports y juegos emulados a Steam\nExec='
            +_quoted(pathlib.Path(app_dir)/'launch.sh')+'\nIcon=deck-library\nStartupWMClass=deck-library\nTerminal=false\nCategories=Game;Utility;\n')


def menu_path(home=None):
    return pathlib.Path(home or pathlib.Path.home())/'.local/share/applications'/MENU_ID


def desktop_dir(home=None,runner=subprocess.run):
    home=pathlib.Path(home or pathlib.Path.home())
    if home==pathlib.Path.home() and shutil.which('xdg-user-dir'):
        try:
            value=runner(['xdg-user-dir','DESKTOP'],capture_output=True,text=True,timeout=5).stdout.strip()
            if value and pathlib.Path(value)!=home:return pathlib.Path(value)
        except (OSError,subprocess.SubprocessError):pass
    return home/'Desktop'


def ensure_menu(app_dir,home=None):
    """The menu entry is what the task manager pin refers to, so it must exist before pinning."""
    path=menu_path(home);path.parent.mkdir(parents=True,exist_ok=True)
    text=entry_text(app_dir)
    if not path.is_file() or path.read_text(errors='replace')!=text:path.write_text(text)
    return path


def has_desktop(home=None,runner=subprocess.run):
    return (desktop_dir(home,runner)/DESKTOP_NAME).is_file()


def set_desktop(enabled,app_dir,home=None,runner=subprocess.run):
    path=desktop_dir(home,runner)/DESKTOP_NAME
    if enabled:
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(entry_text(app_dir));path.chmod(0o755)
    else:
        # Only remove our own icon: a file with that name pointing elsewhere was not created by Deck Library.
        if path.is_file() and 'Name=Deck Library' in path.read_text(errors='replace'):path.unlink()
    return path


# Plasma task manager. While plasmashell runs it owns its configuration and rewrites the file on exit, so changes go
# through its scripting interface; the file is edited only when Plasma is not running (Gaming Mode).

def _plasma_script(source,runner=subprocess.run):
    if not shutil.which('gdbus'):return None
    try:
        result=runner(['gdbus','call','--session','--dest','org.kde.plasmashell','--object-path','/PlasmaShell','--method','org.kde.PlasmaShell.evaluateScript',source],capture_output=True,text=True,timeout=4)
    except (OSError,subprocess.SubprocessError):return None
    if result.returncode!=0:return None
    match=re.match(r"^\('(.*)',\)\s*$",result.stdout.strip(),re.S)
    return match.group(1) if match else ''


_SCRIPT=("var id=%s;var mode=%s;var out=[];"
         "panels().forEach(function(p){p.widgets().forEach(function(w){if(%s.indexOf(w.type)<0)return;"
         "w.currentConfigGroup=['General'];var v=w.readConfig('launchers',[]);var l=[];"
         "if(typeof v=='string'){l=v?v.split(','):[]}else{for(var i=0;i<v.length;i++)l.push(String(v[i]))}"
         "var has=l.indexOf(id)>=0;"
         "if(mode=='add'&&!has){l.push(id);w.writeConfig('launchers',l);has=true}"
         "if(mode=='remove'&&has){l=l.filter(function(x){return x!=id});w.writeConfig('launchers',l);has=false}"
         "out.push(has?'1':'0')})});print(out.join(','))")


def _live(mode,runner=subprocess.run):
    """None when Plasma is not reachable; otherwise one flag per task manager."""
    value=_plasma_script(_SCRIPT%(json.dumps(LAUNCHER),json.dumps(mode),json.dumps(list(TASK_APPLETS))),runner)
    if value is None:return None
    return [v=='1' for v in value.split(',') if v]


def appletsrc(home=None):
    return pathlib.Path(home or pathlib.Path.home())/'.config/plasma-org.kde.plasma.desktop-appletsrc'


def _task_groups(text):
    """Configuration groups ([...][Applets][N][Configuration][General]) of task-manager applets."""
    applets=set()
    section=None
    for line in text.splitlines():
        if line.startswith('['):section=line.strip();continue
        if section and line.strip() in ('plugin='+p for p in TASK_APPLETS):applets.add(section)
    return [s+'[Configuration][General]' for s in applets]


def _file_state(home=None):
    path=appletsrc(home)
    try:text=path.read_text(errors='replace')
    except OSError:return None,[]
    return text,_task_groups(text)


def _launchers(text,group):
    section=None
    for line in text.splitlines():
        if line.startswith('['):section=line.strip();continue
        if section==group and line.startswith('launchers='):return [v for v in line[10:].split(',') if v]
    return []


def is_pinned(home=None,runner=subprocess.run):
    live=_live('read',runner)
    if live is not None:return any(live)
    text,groups=_file_state(home)
    return bool(text) and any(LAUNCHER in _launchers(text,g) for g in groups)


def can_pin(home=None,runner=subprocess.run):
    live=_live('read',runner)
    if live is not None:return bool(live)
    return bool(_file_state(home)[1])


def _edit_file(enabled,home=None):
    text,groups=_file_state(home)
    if not groups:return False
    lines=text.splitlines();section=None;seen=set();result=[]
    for line in lines:
        if line.startswith('['):
            if section in groups and section not in seen and enabled:result.append('launchers='+LAUNCHER);seen.add(section)
            section=line.strip();result.append(line);continue
        if section in groups and line.startswith('launchers='):
            items=[v for v in line[10:].split(',') if v and v!=LAUNCHER]
            if enabled:items.append(LAUNCHER)
            result.append('launchers='+','.join(items));seen.add(section);continue
        result.append(line)
    if section in groups and section not in seen and enabled:result.append('launchers='+LAUNCHER);seen.add(section)
    for group in groups:
        if group not in seen and enabled:result+=['',group,'launchers='+LAUNCHER]
    path=appletsrc(home);backup=path.with_name(path.name+'.deck-library.bak')
    if not backup.exists():shutil.copy2(path,backup)
    path.write_text('\n'.join(result)+'\n');return True


def set_pinned(enabled,app_dir,home=None,runner=subprocess.run):
    if enabled:ensure_menu(app_dir,home)
    live=_live('add' if enabled else 'remove',runner)
    if live is not None:
        if not live:raise ValueError('No se encontró una barra de tareas de Plasma para anclar Deck Library.')
        return True
    if not _edit_file(enabled,home):raise ValueError('No se encontró una barra de tareas de Plasma para anclar Deck Library.')
    return True
