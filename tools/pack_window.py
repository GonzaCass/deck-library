#!/usr/bin/env python3
"""Pack the AppDir that Tauri builds into window.tar.xz, the compiled window shipped inside a release.

Versions before 2.0 reject update packages over 64 MB, so repeated libraries become links, and introspection
files, which the window does not use, are left out. Runs in the release workflow.
"""
import argparse,hashlib,lzma,os,pathlib,shutil,subprocess,tarfile,tempfile

FILTERS=[{'id':lzma.FILTER_X86},{'id':lzma.FILTER_LZMA2,'preset':9,'dict_size':96*1024*1024}]

def link_repeated(root):
    """Keep one copy of each identical file and link the rest to it."""
    seen={}
    for path in sorted(p for p in root.rglob('*') if p.is_file() and not p.is_symlink() and p.stat().st_size):
        key=(hashlib.sha256(path.read_bytes()).hexdigest(),os.access(path,os.X_OK))
        if key in seen:path.unlink();path.symlink_to(os.path.relpath(seen[key],path.parent))
        else:seen[key]=path

def relative_links(root):
    """Links written with the build machine's absolute paths become relative, or go away when they lead nowhere."""
    for path in [p for p in root.rglob('*') if p.is_symlink()]:
        target=os.readlink(path)
        if os.path.isabs(target):
            parts=pathlib.PurePath(target).parts;index=next((i for i,part in enumerate(parts) if part.endswith('.AppDir')),None)
            path.unlink();inside=root.joinpath(*parts[index+1:]) if index is not None else None
            if inside is not None and inside.exists():path.symlink_to(os.path.relpath(inside,path.parent))
        elif not path.exists():path.unlink()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('appdir',type=pathlib.Path);parser.add_argument('output',type=pathlib.Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        root=pathlib.Path(temp)/'appdir';shutil.copytree(args.appdir,root,symlinks=True)
        relative_links(root)
        shutil.rmtree(root/'usr/lib/girepository-1.0',ignore_errors=True)
        subprocess.run(['strip',str(root/'usr/bin/deck-library')],check=True)
        link_repeated(root)
        for path in sorted((p for p in root.rglob('*') if p.is_file() and not p.is_symlink()),key=lambda p:-p.stat().st_size)[:15]:print(path.stat().st_size,path.relative_to(root))
        def clean(info):info.uid=info.gid=0;info.uname=info.gname='';info.mtime=0;info.mode=0o755 if info.isdir() or info.mode&0o100 else 0o644;return info
        with lzma.open(args.output,'wb',format=lzma.FORMAT_XZ,filters=FILTERS) as packed,tarfile.open(fileobj=packed,mode='w') as archive:archive.add(root,'appdir',filter=clean)
    print(args.output,args.output.stat().st_size)

if __name__=='__main__':main()
