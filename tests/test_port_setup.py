"""Where a port wants the original, the player's own copies, and updating through the new interface."""
import json,os,pathlib,tempfile,threading,time,unittest
from unittest.mock import patch
from deck_library import port_media,port_setup,ports,ui_bridge
from deck_library.models import Entry,Store,atomic_json


class ReadsInstructions(unittest.TestCase):
    def hint(self,text,here=''):return port_media.read_document(text,'README.md',here)
    def test_folders_named_by_the_project(self):
        self.assertEqual(self.hint('Place your own copy (`.bin` or `.iso`) in a `discimage` folder beside the executable.')['folder'],'discimage')
        found=self.hint('Your own disc as a raw BIN, placed at `disc/disc1.bin`.');self.assertEqual((found['folder'],found['filename']),('disc','disc1.bin'))
        for text in ('Copy your ROM: it is in the `my-config` folder.','Copy your extracted `.iso` files into the `game_data_root` folder.'):self.assertIsNone(self.hint(text),text)
        self.assertTrue(port_media.asks_itself('Start the program and pick your game folder.'));self.assertFalse(port_media.asks_itself('An agent can browse the game files and make mods.'))
    def test_real_wordings(self):
        for text,folder,name,extension in (
            ('1. Put your disc images (`.iso`) in `original_isos/`, or drop one onto the\n   launcher\'s window.','original_isos','','iso'),
            ('Put your `vf.zip` in the `VirtuaFighter/roms` folder.','VirtuaFighter/roms','vf.zip','zip'),
            ('Put your ROM in the `data` folder next to the executable, named exactly **`pd.ntsc-final.z64`**.','data','pd.ntsc-final.z64','z64'),
            ('Put the `.cue` and its 15 `.bin` files in `data`.','data','','cue'),
            ('Copy the original XCom:Apocalypse .iso file into the "data/" directory.','data','','iso'),
            ('Put your disc image at `disc\\KnowYourRole.cue` (+ `.bin`), then:','disc','KnowYourRole.cue','cue'),
        ):
            with self.subTest(text=text):
                found=self.hint(text);self.assertIsNotNone(found);self.assertEqual((found['folder'],found['filename']),(folder,name))
                self.assertTrue(port_media.accepts(found,'x.'+extension))
    def test_unrelated_sentences_are_ignored(self):
        for text in ('Download `Game-v1.0.zip` from Releases and extract it.','Put your stock ROM in the repository root as `game.z64`, and generate `RecompiledFuncs/`.',
            'Place `SCPH1001.BIN` under `psxrecomp/bios/`.','A verified ROM copy is kept in the data folder.','Drop the `.zip` into `mods/`.','Put your .iso in `../../etc/`.','Put your .iso in `/etc/`.'):
            with self.subTest(text=text):self.assertIsNone(self.hint(text))
    def test_a_readme_inside_the_folder_speaks_for_it(self):
        found=self.hint('Put the disc images (`.iso`) of your own original games here.','original_isos')
        self.assertEqual((found['folder'],found['extensions']),('original_isos',['iso']))
    def test_several_regional_names_keep_the_players_own(self):
        self.assertEqual(self.hint('Put `us.z64`, `eu.z64` or `jp.z64` in the `roms` folder.')['filename'],'')
    def test_a_port_that_asks(self):
        self.assertTrue(port_media.asks_itself('Click "Select ISO" to select your legally obtained copy.'))
        self.assertEqual(port_media.asks_itself('It runs at 60 FPS.'),'')


class Base(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.home=pathlib.Path(temp.name).resolve()
        for name,value in {'HOME':str(self.home),'XDG_DATA_HOME':str(self.home/'.local/share'),'XDG_CACHE_HOME':str(self.home/'.cache')}.items():
            change=patch.dict(os.environ,{name:value});change.start();self.addCleanup(change.stop)
        self.store=Store();self.store.root.mkdir(parents=True)
    def port(self,repository='someone/guitar',setup='',**extra):
        folder=ports.ports_root()/'Guitar';folder.mkdir(parents=True,exist_ok=True);(folder/'run').write_bytes(b'\x7fELF');(folder/'run').chmod(0o755)
        record={'repository':repository,'name':'Guitar Engine','folder':'Guitar','tag':'v1','runtime':'linux','executable':'run','setup':setup,'game_title':'Guitar Hero','original_platform':'PlayStation 2','install_path':str(folder),**extra}
        atomic_json(folder/'.deck-library-port.json',record);atomic_json(self.store.root/'ports.json',{repository:record});return folder,record
    def rom(self,name,system='ps2',data=b'disc'):
        path=self.home/'Emulation/roms'/system/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);return path
    item={'repository':'someone/guitar','name':'Guitar Engine','game_title':'Guitar Hero','platform':'PlayStation 2'}


class PlacesOriginals(Base):
    def setUp(self):
        super().setUp();self.folder,_=self.port();(self.folder/'original_isos').mkdir();(self.folder/'README.md').write_text('Put your disc images (`.iso`) in `original_isos/`.')
    def test_offers_the_matching_game_first_and_links_it(self):
        self.rom('Another.iso');disc=self.rom('Guitar Hero II (USA).iso')
        state=port_setup.status(self.item,self.store)
        self.assertEqual((state['state'],state['folder']),('needs_files',str(self.folder/'original_isos')))
        self.assertEqual([(c['name'],c['match']) for c in state['candidates']],[('Guitar Hero II (USA)',True),('Another',False)])
        port_setup.use(self.item,str(disc),self.store)
        placed=self.folder/'original_isos'/disc.name
        self.assertTrue(placed.samefile(disc),'a hard link takes no extra space');self.assertTrue(disc.is_file())
        self.assertEqual(port_setup.status(self.item,self.store)['state'],'ready')
    def test_one_exact_copy_is_used_without_asking(self):
        self.rom('Guitar Hero (USA).iso');self.assertEqual(port_setup.finish(self.item,self.store)['state'],'ready')
    def test_a_similar_title_is_never_chosen_alone(self):
        self.rom('Guitar Hero II (USA).iso');self.assertEqual(port_setup.finish(self.item,self.store)['state'],'needs_files')
    def test_never_replaces_another_file(self):
        disc=self.rom('Guitar Hero.iso');other=self.folder/'original_isos/Guitar Hero.iso';other.write_bytes(b'something else')
        with self.assertRaises(ValueError):port_media.place(self.folder,port_setup.hint_for(self.store,ports.records(self.store)['someone/guitar']),disc)
        self.assertEqual(other.read_bytes(),b'something else')
    def test_wrong_type_is_refused(self):
        with self.assertRaises(ValueError):port_setup.use(self.item,str(self.rom('game.gba','gba')),self.store)
    def test_cue_brings_its_tracks(self):
        sheet=self.rom('g.cue','psx',b'FILE "g.bin" BINARY\nFILE "../../secret.bin" BINARY\n');self.rom('g.bin','psx')
        placed=port_media.place(self.folder,{'folder':'original_isos','filename':'','extensions':['cue']},sheet)
        self.assertEqual([p.name for p in placed],['g.cue','g.bin'])


class SwitchFiles(Base):
    def test_update_is_found_and_never_offered_as_the_game(self):
        base=self.rom('Zelda[01007EF00011E000][US][v0].nsp','switch');self.rom('E [01007EF00011E800][v65536].nsp','switch');new=self.rom('E [01007EF00011E800][v1114112][UPD1.9.0].nsp','switch');self.rom('DLC [01007EF00011F001][v1].nsp','switch')
        self.assertEqual(port_setup.update_for(base),str(new));self.assertTrue(port_setup.is_update(new));self.assertFalse(port_setup.is_update(base))
        self.assertTrue(port_setup.is_update(base.with_name('DLC [01007EF00011F001][v1].nsp')))
    def test_savage_wind_keeps_its_compiled_game(self):
        from deck_library import switch_port
        data=self.home/'.local/share/savagewind/extracted';(data/'exefs').mkdir(parents=True);(data/'exefs/main').write_bytes(b'x');(data/'swgame.so').write_bytes(b'x');(data/'romfs').mkdir()
        record={'repository':'Revivedx/SavageWindRecomp','folder':'x','runtime':'linux'}
        self.assertFalse(switch_port.prepared(record,self.home));(data/'romfs/Actor').mkdir();self.assertTrue(switch_port.prepared(record,self.home))


class EmulatedGamesWithAPort(Base):
    def test_same_game_and_console_only(self):
        catalog=[{'repository':'revivedx/savagewindrecomp','name':'Savage Wind Recomp','platform':'Switch'},{'repository':'zeldaret/botw','name':'botw','package_role':'source-only'},{'repository':'a/b','name':'Tears','game_title':'The Legend of Zelda: Tears of the Kingdom','list':'Nintendo Switch'}]
        game=Entry('The Legend of Zelda Breath of the Wild',['eden'],'emulated','Switch','/x.nsp')
        self.assertEqual([p['repository'] for p in port_setup.native_ports(game,catalog,self.store,[game])],['revivedx/savagewindrecomp'])
        wiiu=Entry('The Legend of Zelda Breath of the Wild',['cemu'],'emulated','Wii U','/x.wux');self.assertEqual(port_setup.native_ports(wiiu,catalog,self.store,[wiiu]),[])


class Browse(Base):
    def test_only_useful_files_inside_allowed_places(self):
        self.rom('a.iso');self.rom('notes.txt');(self.home/'.ssh').mkdir()
        found=port_setup.browse(str(self.home/'Emulation/roms/ps2'),['iso'],self.home,media=());self.assertEqual([f['name'] for f in found['files']],['a.iso'])
        self.assertNotIn('.ssh',[f['name'] for f in port_setup.browse('',(),self.home,media=())['folders']])
        for path in ('/etc',str(self.home/'../..')):
            with self.assertRaises(ValueError):port_setup.browse(path,(),self.home,media=())


class Updates(Base):
    """The button of the new interface, with the real installer and a release served from memory."""
    def state(self):
        with patch.object(ui_bridge.BridgeState,'_autostart_deckstop_receiver'):value=ui_bridge.BridgeState(self.store,self.home)
        value.catalog_by_repo['someone/guitar']=self.item;return value
    def run_job(self,start):
        job=start()
        for _ in range(200):
            if job['status']!='running':return job
            time.sleep(0.02)
        self.fail('the job never ended')
    def release(self,tag):
        import io,tarfile
        def download(url,target,**_):
            with tarfile.open(target,'w:gz') as archive:
                for name,data,mode in (('run',b'\x7fELF'+tag.encode(),0o755),('README.md',b'Put your disc images (`.iso`) in `original_isos/`.',0o644),('original_isos/README.md',b'Put `.iso` files here.',0o644)):
                    info=tarfile.TarInfo(name);info.size=len(data);info.mode=mode;archive.addfile(info,io.BytesIO(data))
        answer={'tag_name':tag,'assets':[{'name':'guitar-linux-x86_64.tar.gz','browser_download_url':'https://github.com/x','size':0}]}
        return patch.multiple(ports,download=download,release_for=lambda *a,**k:answer),patch.object(port_setup,'readme',return_value=''),patch.object(ui_bridge,'_fetch_port_icon',return_value='')
    def test_update_replaces_the_version_and_keeps_the_players_disc(self):
        folder,_=self.port();(folder/'original_isos').mkdir();(folder/'original_isos/my disc.iso').write_bytes(b'disc')
        state=self.state();a,b,c=self.release('v2')
        with a,b,c:job=self.run_job(lambda:state.install_port('someone/guitar'))
        self.assertEqual((job['status'],job['message']),('done','Listo para jugar.'))
        self.assertEqual(ports.records(self.store)['someone/guitar']['tag'],'v2');self.assertEqual((folder/'run').read_bytes(),b'\x7fELFv2')
        self.assertEqual((folder/'original_isos/my disc.iso').read_bytes(),b'disc')
        self.assertIn('someone/guitar',state._installed_port_repos());self.assertEqual([e.metadata['port_tag'] for e in self.store.load()],['v2'])
    def test_a_new_port_says_that_the_game_is_missing(self):
        state=self.state();a,b,c=self.release('v1')
        with a,b,c:job=self.run_job(lambda:state.install_port('someone/guitar'))
        self.assertEqual(job['status'],'needs_files');self.assertTrue(job['game_id'])
        disc=self.rom('Guitar Hero II.iso')
        with b,c:job=self.run_job(lambda:state.port_use('someone/guitar',str(disc)))
        self.assertEqual(job['status'],'done')
    def test_a_lost_folder_is_reinstalled(self):
        folder,_=self.port()
        import shutil;shutil.rmtree(folder);self.assertEqual(port_setup.status(self.item,self.store)['state'],'missing')
        state=self.state();a,b,c=self.release('v2')
        with a,b,c:job=self.run_job(lambda:state.install_port('someone/guitar'))
        self.assertEqual(job['status'],'needs_files');self.assertTrue((folder/'run').is_file())
    def test_a_failed_download_keeps_the_installed_version(self):
        folder,_=self.port();state=self.state()
        with patch.object(ports,'release_for',side_effect=ValueError('sin red')):job=self.run_job(lambda:state.install_port('someone/guitar'))
        self.assertEqual((job['status'],job['message']),('error','sin red'));self.assertTrue((folder/'run').is_file())


class CatalogPage(unittest.TestCase):
    items=[{'repository':'a/old','name':'Zelda','platform':'Switch','added_at':1},{'repository':'a/new','name':'Mario Kart','platform':'Switch 2','added_at':9},{'repository':'revivedx/savagewindrecomp','name':'Savage Wind Recomp','platform':'Switch'}]
    def names(self,**k):return [x['repository'] for x in ui_bridge._catalog_page(self.items,{'a/old'},**k)[1]]
    def test_filters(self):
        self.assertEqual(self.names(sort='new'),['a/new','a/old','revivedx/savagewindrecomp'])
        self.assertEqual(self.names(show='installed'),['a/old']);self.assertEqual(self.names(query='kart mario'),['a/new'])
        self.assertEqual(self.names(query='breath wild'),['revivedx/savagewindrecomp'],'a port is found by the name of its game')
        self.assertEqual(ui_bridge._catalog_page(self.items,set(),offset=1,limit=1,sort='new')[1][0]['repository'],'a/old')


if __name__=='__main__':unittest.main()
