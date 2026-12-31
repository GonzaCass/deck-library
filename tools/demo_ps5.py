"""A PS5 that is not there, for screenshots: public homebrew with its icon from the catalogue, sample versions no games, and invented users with their saves.

`preview_ui.py --ps5` puts it behind the address 192.168.1.30. On its own it prints the port of its FTP server, for the screenshots of other programs.
"""
import http.server,json,pathlib,sqlite3,sys,tempfile,threading

ROOT=pathlib.Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
ADDRESS='192.168.1.30'
APPS={'PPSA99016':('ProsperoEden','heydemoura/ProsperoEden','v0.1'),'PPSA98510':('SwanStationPS5','darkxex/SwanStationPS5','v1.6.0'),'PPSA99922':('Snes9x PS5','MisterTemaki/snes9xPS5','v1.0.0'),
      'PPSA99921':('Genesis Plus GX PS5','MisterTemaki/genplusgxPS5','v1.0.0'),'PPSA77305':('PSteroid5','',''),'PPSA50001':('SudokuZen','Bruce303lee/sudokuzen','')}
PAGES={8084:'Payload Manager',8181:'File Manager'}
PAYLOADS={'zftpd':'v1.8.0','ps5-web-file-manager':'v1.10','shsrv':'','kstuff-lite':'v1.0'}  # '' has the published version

# Invented games and users.
GAMES={'PPSA00101':'Aurora Circuit','PPSA00102':'Clockwork Harbor','PPSA00103':'Lunar Courier','PPSA00104':'Glass Canyon','PPSA00105':'Midnight Relay','CUSA00106':'Comet Arcade'}
USERS={'1a2b3c01':('Alex',{'PPSA00101':3,'PPSA00102':5,'PPSA00103':1,'PPSA00104':8,'CUSA00106':2}),'1a2b3c02':('Sam',{'PPSA00101':2,'PPSA00105':4}),'1a2b3c03':('Robin',{'PPSA00103':6})}

def database(create,insert,rows):
    with tempfile.TemporaryDirectory() as folder:
        path=pathlib.Path(folder,'d.db');base=sqlite3.connect(path);base.executescript(create);base.executemany(insert,rows);base.commit();base.close()
        return path.read_bytes()

def saves():
    result={'/system_data/priv/mms/app.db':database('CREATE TABLE tbl_contentinfo(titleId,titleName)','INSERT INTO tbl_contentinfo VALUES(?,?)',list(GAMES.items()))}
    for user,(name,games) in USERS.items():
        result[f'/user/home/{user}/username.dat']=name.encode()+bytes(4)
        for folder,start in (('savedata_prospero','PPSA'),('savedata','CUSA')):
            rows=[]
            for title,amount in games.items():
                if not title.startswith(start):continue
                for number in range(amount):
                    result[f'/user/home/{user}/{folder}/{title}/sdimg_SAVE{number}']=bytes([number+1])*(3+number)*400_000
                    rows.append((title,f'SAVE{number}',f'Partida {number+1}',f'2026-12-{10+number+len(title)%3:02}T21:{number%6}5:00.00Z'))
            result[f'/system_data/{folder}/{user}/db/user/savedata.db']=database('CREATE TABLE savedata(title_id,dir_name,main_title,sub_title,detail,user_param,blocks,free_blocks,size_kib,system_blocks,mtime)',"INSERT INTO savedata VALUES(?,?,?,'','',0,96,1,3072,0,?)",rows)
    return result

def files():
    from deck_library import ps5_catalog,updates
    read=lambda url:updates.fetch(url,8*1024**2)
    listed={app['titleid']:app for app in json.loads(read(ps5_catalog.APPS+'index.json'))['apps']}
    result=saves()
    for ident,(name,repo,version) in APPS.items():
        entry,base=listed.get(ident,{}),'/data/homebrew/'+ident
        version=version or entry.get('version','1.0')
        result[base+'/eboot.bin']=b'demo'
        result[base+'/sce_sys/param.json']=json.dumps({'titleId':ident,'contentVersion':'01.000.000','localizedParameters':{'defaultLanguage':'en-US','en-US':{'titleName':name}}}).encode()
        result[base+'/recompstore-install.json']=json.dumps({'name':name,'version':version,**({'source':'github:'+repo} if repo else {})}).encode()
        if entry.get('icon_small'):result[base+'/sce_sys/icon0.png']=read(entry['icon_small'])
    for number in range(3):result[f'/data/homebrew/PPSA77305/save/slot{number}.sav']=b'demo'*(900+number)
    result['/data/homebrew/PPSA50001/save/progress.json']=b'demo'*220
    for item in json.loads(read(ps5_catalog.PAYLOADS))['payloads']:
        if item['id'] in PAYLOADS:
            old=PAYLOADS[item['id']];data=b'\x7fELF demo'
            base=f'/data/pldmgr/payloads/repo/{item["id"]}@{ps5_catalog.SOURCE}'
            result[f'{base}/{item["filename"]}']=data
            result[base+'/meta.json']=json.dumps({**item,'kind':'repo','version':old or item['version'],'checksum':'0'*64 if old else item['checksum'],'source_url':ps5_catalog.PAYLOADS}).encode()
    return result

def page(port,title):
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body=f'<!doctype html><title>{title}</title>'.encode()
            self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*_):pass
    try:server=http.server.ThreadingHTTPServer(('127.0.0.1',port),Page)
    except OSError:return
    threading.Thread(target=server.serve_forever,daemon=True).start()

def start():
    """(host, port) of its FTP server."""
    from test_ps5 import FakeConsole
    console=FakeConsole(files())
    for port,title in PAGES.items():page(port,title)
    return console.target

def join(store,entries,folder):
    """Preview only: the sample console answers at ADDRESS, and the emulated sample games have a file to send."""
    from deck_library import ps5_ftp,ps5_sites
    target=start();real=ps5_ftp.address;look=ps5_sites.look
    ps5_sites.look=lambda host,candidates,*rest:look(host,[port for port in candidates if port in PAGES],*rest)  # nothing else of this computer
    ps5_ftp.address=lambda value:target if str(value).split(':')[0]==ADDRESS else real(value)
    roms=pathlib.Path(folder)/'Emulation/roms'
    def rom(system,name,data,size):
        path=roms/system/name;path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('wb') as out:out.write(data);out.truncate(size)
        return path
    for index,entry in enumerate(entries):
        if entry.kind=='emulated':entry.command=['/bin/true',str(rom('switch',entry.name+'.xci',bytes(0x100)+b'HEAD',(3+index)*700_000_000))]
    for system,names in {'snes':('Granite Run.sfc','Moonfield.sfc','Echo Harbor.sfc'),'psx':('Midnight Relay.chd','Clockwork Trail.chd'),'megadrive':('Vector Arena.md','Deep Current.md')}.items():
        for name in names:rom(system,name,b'MComprHD' if system=='psx' else b'demo',410_000_000 if system=='psx' else 2_000_000)

if __name__=='__main__':
    print(start()[1],flush=True)
    threading.Event().wait()
