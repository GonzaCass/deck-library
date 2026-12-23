#!/usr/bin/env python3
"""Pack the AppDir that Tauri builds into window.tar.xz, the compiled window shipped inside a release.

Versions before 2.0 reject update packages over 64 MB, so repeated libraries become links and the parts of
WebKit's dependencies that Deck Library never uses (speech voices, AV1 encoders) are replaced by empty
libraries with the same symbols. Needs gcc, nm and readelf; runs in the release workflow.
"""
import argparse,hashlib,lzma,os,pathlib,re,shutil,subprocess,tarfile,tempfile

UNUSED=re.compile(r'^lib(flite.*|SvtAv1Enc|rav1e|aom)\.so')
FILTERS=[{'id':lzma.FILTER_X86},{'id':lzma.FILTER_LZMA2,'preset':9,'dict_size':96*1024*1024}]

def run(*command):return subprocess.run(command,check=True,capture_output=True,text=True).stdout

def stub(library):
    """Same SONAME and exported symbols, without the code or data."""
    soname=re.search(r'SONAME.*\[(.+?)\]',run('readelf','-d',str(library)))
    lines=['.text']
    for row in run('nm','-D','--defined-only','-S',str(library)).splitlines():
        fields=row.split();name,kind=fields[-1],fields[-2]
        if '@' in name or kind=='A':raise SystemExit(f'{library.name}: versioned symbol {name}')
        size=int(fields[1],16) if len(fields)==4 else 0
        if kind in 'TtWwi':lines+=['.text',f'.globl {name}',f'.type {name},@function',f'{name}: xor %eax,%eax','ret']
        else:lines+=['.bss','.balign 32',f'.globl {name}',f'.type {name},@object',f'.size {name},{max(size,8)}',f'{name}: .zero {max(size,8)}']
    lines.append('.section .note.GNU-stack,"",@progbits')
    with tempfile.TemporaryDirectory() as temp:
        source=pathlib.Path(temp)/'stub.s';source.write_text('\n'.join(lines)+'\n')
        run('gcc','-shared','-nostdlib','-s','-Wl,-soname,'+(soname[1] if soname else library.name),'-o',str(library),str(source))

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
        for library in sorted((root/'usr/lib').iterdir()):
            if library.is_file() and not library.is_symlink() and UNUSED.match(library.name):stub(library);print('stub',library.name)
        run('strip',str(root/'usr/bin/deck-library'))
        link_repeated(root)
        for path in sorted((p for p in root.rglob('*') if p.is_file() and not p.is_symlink()),key=lambda p:-p.stat().st_size)[:15]:print(path.stat().st_size,path.relative_to(root))
        def clean(info):info.uid=info.gid=0;info.uname=info.gname='';info.mtime=0;info.mode=0o755 if info.isdir() or info.mode&0o100 else 0o644;return info
        with lzma.open(args.output,'wb',format=lzma.FORMAT_XZ,filters=FILTERS) as packed,tarfile.open(fileobj=packed,mode='w') as archive:archive.add(root,'appdir',filter=clean)
    print(args.output,args.output.stat().st_size)

if __name__=='__main__':main()
