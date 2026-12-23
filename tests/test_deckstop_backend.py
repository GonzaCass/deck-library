"""Deckstop sync on the Deck: received bundles, BIOS import, workspace browsing and shared folders stay inside their places."""
import io,os,pathlib,stat,tempfile,time,unittest,zipfile
from unittest.mock import patch
from deck_library import deck_workspace,ecosystem,received_folders,sync_folders
from deck_library.models import Store

GiB=1024**3

def bundle(files,symlink=None):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for name,body in files.items():
            info=zipfile.ZipInfo(name,date_time=(2026,1,1,12,0,0));info.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(info,body)
        if symlink:
            info=zipfile.ZipInfo(symlink[0]);info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,symlink[1])
    return data.getvalue()

class SyncBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name)/'home';self.home.mkdir()
        self.store=Store(self.home/'.local/share/deck-library');self.store.root.mkdir(parents=True)
        roomy={'free_bytes':500*GiB,'reserve_bytes':GiB,'usable_bytes':499*GiB,'mount':'/','id':'1'}
        self.space=patch.object(ecosystem,'volume_info',return_value=roomy);self.space.start()
        self.emu=patch.object(ecosystem,'emudeck_paths',return_value={'installed':False});self.emu.start()
    def tearDown(self):
        self.space.stop();self.emu.stop();self.temp.cleanup()
    def send(self,files,meta=None,symlink=None):
        data=bundle(files,symlink)
        return ecosystem.receive_sync_bundle(self.store,{'category':'partidas',**(meta or {})},len(data),io.BytesIO(data),home=self.home)
    def test_names_that_try_to_leave_the_destination_are_skipped(self):
        result=self.send({'ok/save.srm':b'1','../escape.srm':b'2','a/../../up.srm':b'3','.hidden.srm':b'4','x/.git/config':b'5'},symlink=('link.srm','/etc/passwd'))
        destination=pathlib.Path(result['destination'])
        self.assertEqual(result['copied'],1);self.assertEqual((destination/'ok/save.srm').read_bytes(),b'1')
        self.assertFalse((destination.parent/'escape.srm').exists());self.assertFalse((self.home/'up.srm').exists())
        self.assertFalse((destination/'link.srm').exists());self.assertEqual(result['skippedOs'],5)
    def test_windows_programs_never_land_on_steamos(self):
        result=self.send({'game/run.exe':b'MZ','game/lib.dll':b'MZ','game/save.srm':b'1'})
        destination=pathlib.Path(result['destination'])
        self.assertEqual(result['copied'],1);self.assertFalse((destination/'game/run.exe').exists())
    def test_conflict_policies(self):
        first=self.send({'s.srm':b'old'});target=pathlib.Path(first['destination'])/'s.srm'
        self.send({'s.srm':b'new!'},{'conflictPolicy':'skip'});self.assertEqual(target.read_bytes(),b'old')
        self.send({'s.srm':b'new!'},{'conflictPolicy':'overwrite'});self.assertEqual(target.read_bytes(),b'new!')
        os.utime(target,(time.time(),time.time()))  # the Deck copy is now newer than the bundle's 2026-01-01 file
        self.send({'s.srm':b'older bundle'},{'conflictPolicy':'newer'});self.assertEqual(target.read_bytes(),b'new!')
    def emudeck(self):
        base=self.home/'Emulation';real=self.home/'.var/app/retro/saves';real.mkdir(parents=True);(base/'saves/retroarch').mkdir(parents=True);(base/'roms/gc').mkdir(parents=True)
        (base/'saves/retroarch/saves').symlink_to(real);(base/'saves/retroarch/evil').symlink_to('/etc')
        self.emu.stop();self.emu=patch.object(ecosystem,'emudeck_paths',return_value={'installed':True,'saves':str(base/'saves'),'roms':str(base/'roms')});self.emu.start();return base,real
    def test_saves_reach_the_emulator_through_emudeck_links(self):
        base,real=self.emudeck();(real/'zelda.srm').write_bytes(b'mine')
        result=self.send({'retroarch/saves/zelda.srm':b'from pc','snes/mario.srm':b'x','retroarch/evil/passwd':b'x'},{'conflictPolicy':'overwrite'})
        self.assertEqual((real/'zelda.srm').read_bytes(),b'from pc')
        self.assertEqual((pathlib.Path(result['backup'])/'retroarch/saves/zelda.srm').read_bytes(),b'mine','the replaced save is kept')
        self.assertEqual(result['archived'],2);self.assertTrue((self.home/'DeckLibrary/partidas/snes/mario.srm').is_file());self.assertFalse((base/'saves/snes').exists())
    def test_roms_use_the_console_folder_emudeck_already_has(self):
        base,_=self.emudeck();self.send({'gamecube/a.iso':b'1','psx/b.cue':b'2'},{'category':'roms'})
        self.assertTrue((base/'roms/gc/a.iso').is_file());self.assertTrue((base/'roms/psx/b.cue').is_file());self.assertFalse((base/'roms/gamecube').exists())
    def test_received_games_are_added_to_the_library(self):
        import threading
        from deck_library import ui_bridge
        with patch.object(ui_bridge.BridgeState,'_autostart_deckstop_receiver'):state=ui_bridge.BridgeState(self.store,self.home)
        for category,expected in (('roms',True),('bios',False)):
            done=threading.Event()
            with patch.object(state,'rescan_library',side_effect=done.set):
                state._on_synced({'category':category,'copied':1});self.assertEqual(done.wait(2 if expected else 0.2),expected)
    def test_not_enough_space_refuses_before_reading_the_stream(self):
        tight={'free_bytes':GiB+10,'reserve_bytes':GiB,'usable_bytes':10,'mount':'/','id':'1'}
        stream=io.BytesIO(b'never read')
        with patch.object(ecosystem,'volume_info',return_value=tight),self.assertRaisesRegex(ValueError,'espacio'):
            ecosystem.receive_sync_bundle(self.store,{'category':'partidas','totalBytes':100},100,stream,home=self.home)
        self.assertEqual(stream.tell(),0)
    def test_a_damaged_or_short_bundle_is_refused_without_files(self):
        with self.assertRaisesRegex(ValueError,'dañado'):ecosystem.receive_sync_bundle(self.store,{'category':'partidas'},10,io.BytesIO(b'not a zip!'),home=self.home)
        with self.assertRaisesRegex(ValueError,'interrumpió'):ecosystem.receive_sync_bundle(self.store,{'category':'partidas'},100,io.BytesIO(b'short'),home=self.home)
        destination,_=ecosystem.resolve_category_path('partidas',self.store,self.home)
        self.assertEqual([p.name for p in destination.iterdir()] if destination.exists() else [],[])
    def test_unknown_category_and_advanced_destinations_are_checked(self):
        with self.assertRaisesRegex(ValueError,'desconocida'):self.send({'a.srm':b'1'},{'category':'nope'})
        for subpath in ('../outside','.config/autostart','a/../../b'):
            with self.assertRaises(ValueError):ecosystem.resolve_advanced_destination('home',subpath,self.store,self.home)
        with self.assertRaisesRegex(ValueError,'ubicación'):ecosystem.resolve_advanced_destination('root',"",self.store,self.home)
        with self.assertRaisesRegex(ValueError,'internos'):
            ecosystem.resolve_advanced_destination('home','',self.store,self.store.root)

class BiosImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name)/'home';self.home.mkdir()
        self.store=Store(self.home/'state');self.store.root.mkdir()
        self.emu=patch.object(ecosystem,'emudeck_paths',return_value={'installed':False});self.emu.start()
    def tearDown(self):self.emu.stop();self.temp.cleanup()
    def test_zip_wrapper_folder_is_dropped_and_escapes_are_ignored(self):
        archive=pathlib.Path(self.temp.name)/'bios.zip';archive.write_bytes(bundle({'bios/scph1001.bin':b'B'*16,'../evil.bin':b'x','bios/tool.exe':b'MZ'}))
        result=ecosystem.import_local_bios(self.store,str(archive),self.home)
        destination=pathlib.Path(result['destination'])
        self.assertTrue((destination/'scph1001.bin').is_file());self.assertEqual(result['copied'],1);self.assertEqual(result['skipped_os'],1)
        self.assertFalse((destination.parent/'evil.bin').exists())
        self.assertEqual(ecosystem.import_local_bios(self.store,str(archive),self.home)['skipped'],1,'same file is not copied twice')
    def test_missing_path_is_reported(self):
        with self.assertRaisesRegex(ValueError,'no existe'):ecosystem.import_local_bios(self.store,str(pathlib.Path(self.temp.name)/'none'),self.home)

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name).resolve()
        (self.home/'Saves/Game').mkdir(parents=True);(self.home/'.ssh').mkdir();(self.home/'keyrings').mkdir()
        self.store=Store(self.home/'state');self.store.root.mkdir()
        self.roots=patch.object(deck_workspace,'roots',return_value={'home':self.home});self.roots.start()
    def tearDown(self):self.roots.stop();self.temp.cleanup()
    def test_the_paired_pc_browses_only_visible_ordinary_folders(self):
        listing=deck_workspace.command(self.store,{'action':'browse','root':'home','path':''})
        self.assertIn('Saves',listing['children']);self.assertNotIn('.ssh',listing['children']);self.assertNotIn('keyrings',listing['children']);self.assertNotIn('state',listing['children'])
        for bad in ('.ssh','keyrings','Saves/../..','state'):
            with self.assertRaises(ValueError):deck_workspace.command(self.store,{'action':'browse','root':'home','path':bad})
        with self.assertRaises(ValueError):deck_workspace.command(self.store,{'action':'browse','root':'system','path':''})
    def test_game_commands_need_a_real_id_and_the_open_app(self):
        with self.assertRaises(ValueError):deck_workspace.command(self.store,{'action':'game-play','id':'../../x'})
        with self.assertRaisesRegex(ValueError,'Abrir Deck Library'):deck_workspace.command(self.store,{'action':'game-play','id':'a'*20})
        with self.assertRaisesRegex(ValueError,'no está disponible'):deck_workspace.command(self.store,{'action':'run-shell'})

class SharedFolderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name).resolve()
        self.store=Store(self.home/'state');self.store.root.mkdir();(self.home/'Saves').mkdir()
        self.patch=patch.object(sync_folders.Path,'home',return_value=self.home);self.patch.start()
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def test_only_save_and_config_files_without_secrets_are_accepted(self):
        for good in ('slot1.srm','sub/game.state','cfg/settings.ini'):self.assertTrue(sync_folders.valid(good),good)
        for bad in ('run.exe','prod.keys','tokens.json','../x.srm','.hidden.srm','a/'*9+'x.srm','nul.srm'):self.assertFalse(sync_folders.valid(bad),bad)
    def test_folders_must_be_specific_and_outside_the_app_state(self):
        for bad in (self.home,self.store.root,self.home/'missing'):
            with self.assertRaises(ValueError):sync_folders.register(self.store,'saves',str(bad))
        sync_folders.register(self.store,'saves',str(self.home/'Saves'))
        self.assertEqual(sync_folders.folders(self.store),{'saves':str(self.home/'Saves')})
    def test_writes_back_up_the_previous_file_and_refuse_a_changed_destination(self):
        sync_folders.register(self.store,'saves',str(self.home/'Saves'));(self.home/'Saves/a.srm').write_bytes(b'old')
        from deck_library import sync_data
        import base64
        expected=sync_data.revision(sync_folders.snapshot(self.store,'saves'))
        sync_folders.apply(self.store,'saves',{'a.srm':base64.b64encode(b'new').decode()},expected,sync_data.revision)
        self.assertEqual((self.home/'Saves/a.srm').read_bytes(),b'new')
        self.assertEqual([p.read_bytes() for p in (self.store.root/'sync-backups').rglob('a.srm')],[b'old'])
        with self.assertRaisesRegex(ValueError,'cambió'):sync_folders.apply(self.store,'saves',{'a.srm':base64.b64encode(b'x').decode()},expected,sync_data.revision)

class ReceivedFolderTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def receive(self,files,label='Carpeta'):
        data=bundle(files);return received_folders.receive(label,len(data),io.BytesIO(data),root=self.root)
    def test_a_folder_arrives_whole_or_not_at_all(self):
        result=self.receive({'a/b.txt':b'1','c.txt':b'2'})
        self.assertEqual((pathlib.Path(result['folder'])/'a/b.txt').read_bytes(),b'1')
        for files in ({'../x.txt':b'1'},{'A.txt':b'1','a.txt':b'2'},{'C:/x.txt':b'1'}):
            with self.assertRaises(ValueError):self.receive(files,'Otra')
        self.assertFalse((self.root/'Otra').exists());self.assertFalse((self.root.parent/'x.txt').exists())
        for label in ('../up','.oculta','a/b'):
            with self.assertRaises(ValueError):self.receive({'x.txt':b'1'},label)
    def test_a_second_folder_with_the_same_name_does_not_overwrite(self):
        first=self.receive({'x.txt':b'1'});second=self.receive({'x.txt':b'2'})
        self.assertNotEqual(first['folder'],second['folder']);self.assertEqual((pathlib.Path(first['folder'])/'x.txt').read_bytes(),b'1')

class SentGameTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name).resolve()
        self.patch=patch('pathlib.Path.home',return_value=self.home);self.patch.start()
        self.store=Store(self.home/'state');self.store.root.mkdir()
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def send(self,files,**manifest):
        from deck_library import deck_game_import
        data=bundle(files);value={'id':'ab'*10,'title':'Juego','type':'port','system':'linux','main':'game/run',**manifest}
        return deck_game_import.receive_game(self.store,value,len(data),io.BytesIO(data))
    def test_a_native_port_is_registered_and_made_executable(self):
        elf=b'\x7fELF\x02\x01\x01\0'+b'\0'*10+(62).to_bytes(2,'little')+b'rest'
        result,entry=self.send({'game/run':elf})
        self.assertTrue(result['registered']);self.assertEqual(entry.kind,'port')
        self.assertTrue(os.access(entry.source,os.X_OK));self.assertEqual(entry.command,[entry.source])
        self.assertIn(entry.id,[e.id for e in self.store.load()])
    def test_windows_programs_and_escaping_launchers_are_refused(self):
        with self.assertRaisesRegex(ValueError,'SteamOS'):self.send({'game/run.exe':b'MZ'},main='game/run.exe')
        with self.assertRaisesRegex(ValueError,'arranque'):self.send({'game/run':b'x'},main='../run')
        with self.assertRaisesRegex(ValueError,'ficha'):self.send({'game/run':b'x'},id='../../etc')
        self.assertEqual(self.store.load(),[])

class GitHubCacheTests(unittest.TestCase):
    """Unchanged GitHub answers come from the local copy (304), and a used-up hourly limit falls back to it."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'XDG_CACHE_HOME':self.temp.name});self.env.start()
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def response(self,body,etag):
        class Answer(io.BytesIO):
            url='https://api.github.com/repos/a/b/releases/latest'
            def __init__(self):super().__init__(body);self.headers={'ETag':etag}
            def __enter__(self):return self
            def __exit__(self,*_):return False
        return Answer()
    def test_conditional_requests_and_rate_limit_fallback(self):
        import urllib.error
        from deck_library import updates
        url='https://api.github.com/repos/a/b/releases/latest';seen=[]
        def first(request,timeout=0):seen.append(request.get_header('If-none-match'));return self.response(b'{"tag_name":"v1"}','"abc"')
        with patch.object(updates.urllib.request,'urlopen',side_effect=first):self.assertEqual(updates.fetch_json(url)['tag_name'],'v1')
        def unchanged(request,timeout=0):
            seen.append(request.get_header('If-none-match'));raise urllib.error.HTTPError(url,304,'Not Modified',{},None)
        with patch.object(updates.urllib.request,'urlopen',side_effect=unchanged):self.assertEqual(updates.fetch_json(url)['tag_name'],'v1')
        self.assertEqual(seen,[None,'"abc"'])
        def limited(request,timeout=0):raise urllib.error.HTTPError(url,403,'Forbidden',{'X-RateLimit-Remaining':'0'},None)
        with patch.object(updates.urllib.request,'urlopen',side_effect=limited):
            self.assertEqual(updates.fetch_json(url)['tag_name'],'v1','the last known answer is used')
            with self.assertRaises(updates.RateLimited):updates.fetch_json('https://api.github.com/repos/other/repo/releases/latest')
    def test_downloads_are_never_cached(self):
        from deck_library import updates
        with patch.object(updates.urllib.request,'urlopen',return_value=self.response(b'x','"e"')):
            updates.fetch('https://github.com/a/b/releases/download/v1/file.tar.gz',limit=updates.DOWNLOAD_LIMIT)
        self.assertEqual(list(pathlib.Path(self.temp.name).rglob('*.json')),[])

class LocatePortTests(unittest.TestCase):
    """A port moved to another folder can be pointed to its new place from the new UI."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name).resolve()
        self.patch=patch('pathlib.Path.home',return_value=self.home);self.patch.start()
        from deck_library.models import Entry
        self.store=Store(self.home/'.local/share/deck-library');self.store.root.mkdir(parents=True)
        moved=self.home/'ports'/'MiPort';moved.mkdir(parents=True);(moved/'game.AppImage').write_bytes(b'\x7fELF');(moved/'game.AppImage').chmod(0o755)
        self.entry=Entry('Mi port',[str(self.home/'viejo/game.AppImage')],kind='port',platform='Linux',source=str(self.home/'viejo/game.AppImage'),cwd=str(self.home/'viejo'))
        self.store.save([self.entry]);self.moved=moved
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def test_candidates_and_linking(self):
        from deck_library import ui_bridge
        state=ui_bridge.BridgeState(self.store,pathlib.Path(__file__).resolve().parent.parent)
        info=state.locate_info(self.entry.id)
        self.assertTrue(info['supported']);self.assertIn(str(self.moved),info['candidates'])
        result=state.locate(self.entry.id,str(self.moved))
        self.assertTrue(result['located'])
        saved=next(e for e in self.store.load() if e.id==self.entry.id)
        self.assertEqual(saved.source,str(self.moved/'game.AppImage'));self.assertEqual(saved.command[0],str(self.moved/'game.AppImage'))
        with self.assertRaises(ValueError):state.locate(self.entry.id,str(self.home/'no-existe'))
        with self.assertRaises(KeyError):state.locate_info('0'*20)

class UpdateCheckQuotaTests(unittest.TestCase):
    """An installed port already on the latest tag is confirmed through the github.com page, without an API query."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(pathlib.Path(self.temp.name)/'s')
        from deck_library import ports
        self.ports=ports
        self.records=patch.object(ports,'records',return_value={'owner/game':{'name':'Game','tag':'v1.2.0','folder':'Game'}});self.records.start()
    def tearDown(self):self.records.stop();self.temp.cleanup()
    def test_same_tag_skips_the_api(self):
        with patch.object(self.ports,'web_latest_tag',return_value='v1.2.0'),patch.object(self.ports,'release_for') as api:
            self.assertEqual(self.ports.installed_updates(self.store),[]);api.assert_not_called()
    def test_newer_tag_or_unknown_page_still_uses_the_api(self):
        for web in ('v1.3.0',None):
            with patch.object(self.ports,'web_latest_tag',return_value=web),patch.object(self.ports,'release_for',return_value={'tag_name':'v1.3.0','assets':[]}) as api:
                self.ports.installed_updates(self.store);api.assert_called_once()
    def test_web_tag_parsing(self):
        class Answer:
            def __init__(self,url):self.url=url
            def __enter__(self):return self
            def __exit__(self,*_):return False
        cases={'https://github.com/owner/game/releases/tag/v2.0.1':'v2.0.1','https://github.com/owner/game/releases':None,'https://evil.example/owner/game/releases/tag/v9':None}
        for url,expected in cases.items():
            with patch.object(self.ports.urllib.request,'urlopen',return_value=Answer(url)):self.assertEqual(self.ports.web_latest_tag('owner/game'),expected,url)
        self.assertIsNone(self.ports.web_latest_tag('../etc'))

if __name__=='__main__':unittest.main()


class PlayerGameTest(unittest.TestCase):
    def test_sober_shortcut_is_listed_as_roblox(self):
        from deck_library.models import Entry
        from deck_library.steam_inventory import name_player_games
        command = ['/usr/bin/flatpak', 'run', '--command=sober', 'org.vinegarhq.Sober', '--', '@@u', '@@']
        entry = Entry('Sober', command, 'steam', 'Steam', '/usr/bin/flatpak', '/usr/bin/', metadata={'steam_name': 'Sober'})
        renamed = Entry('Mi Roblox', command, 'steam', 'Steam', '/usr/bin/flatpak', '/usr/bin/', metadata={'steam_name': 'Sober'})
        other = Entry('Sober', ['/usr/bin/other'], 'steam', 'Steam', '/usr/bin/other', '/usr/bin/', metadata={'steam_name': 'Sober'})
        name_player_games([entry, renamed, other])
        self.assertEqual((entry.name, entry.platform), ('Roblox', 'Roblox'))
        self.assertEqual(entry.metadata['steam_name'], 'Sober')
        self.assertEqual(renamed.name, 'Mi Roblox')  # a name the user chose is kept
        self.assertEqual(other.name, 'Sober')
