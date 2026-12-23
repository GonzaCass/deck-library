"""Small copies of covers for the lists of the interface.

Covers are kept at the size they were downloaded, often 600x900 or more, and shown at about 180 pixels. Reducing
them again on every frame of a movement is what made long lists stutter.
"""
import hashlib
import os
import pathlib
import threading

WIDTH = 360
KEEP = 2000
_lock = threading.Lock()


def small(path: pathlib.Path, folder: pathlib.Path) -> pathlib.Path:
    """The reduced copy of a cover, made the first time it is asked for. The original when it cannot be reduced."""
    try:
        info = path.stat()
        key = hashlib.sha256(f'{path}|{info.st_mtime_ns}|{info.st_size}|{WIDTH}'.encode()).hexdigest()
        ready = next((p for p in (folder / f'{key}.jpg', folder / f'{key}.png') if p.is_file()), None)
        if ready:
            return ready
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf, GLib
    except (OSError, ImportError, ValueError):
        return path
    try:
        _, width, height = GdkPixbuf.Pixbuf.get_file_info(str(path))
        if width <= WIDTH or path.suffix.lower() == '.gif':
            return path
        image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), WIDTH, -1, True)
        folder.mkdir(parents=True, exist_ok=True)
        alpha = image.get_has_alpha()
        target = folder / f'{key}.{"png" if alpha else "jpg"}'
        draft = folder / f'{key}.{os.getpid()}-{threading.get_ident()}.part'
        try:
            if alpha:
                image.savev(str(draft), 'png', [], [])
            else:
                image.savev(str(draft), 'jpeg', ['quality'], ['90'])
            os.replace(draft, target)
        finally:
            draft.unlink(missing_ok=True)
        _prune(folder)
        return target
    except (OSError, GLib.Error):
        return path


def _prune(folder: pathlib.Path) -> None:
    """Copies of covers that changed or went away do not pile up."""
    with _lock:
        copies = [p for p in folder.iterdir() if p.suffix in ('.jpg', '.png')]
        if len(copies) > KEEP:
            for old in sorted(copies, key=lambda p: p.stat().st_mtime)[:len(copies) - KEEP * 3 // 4]:
                old.unlink(missing_ok=True)
