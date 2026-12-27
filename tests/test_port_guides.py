"""Building a port by oneself: the project is downloaded, the commands carry this Deck's paths and the finished game is found."""
import json,os,pathlib,shutil,subprocess,tempfile,threading,unittest
from unittest.mock import patch
from deck_library import port_availability,port_guides,port_setup,ports,ui_tools
from deck_library.models import Entry,Store
from deck_library.ui_bridge import BridgeState
ROOT=pathlib.Path(__file__).resolve().parents[1];KYUJO='clearmoon247/kyujo-trilogy'

class GuideTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.home=pathlib.Path(temp.name)/'home';self.home.mkdir()
        environment=patch.dict(os.environ,{'HOME':str(self.home),'XDG_DATA_HOME':str(self.home/'.local/share')});environment.start();self.addCleanup(environment.stop)
        self.store=Store(self.home/'state');self.store.root.mkdir();(self.store.root/'catalog-ports.json').write_text(json.dumps({'apps':[{'name':'Kyujo Trilogy','repository':KYUJO,'game_title':'Pokemon Stadium','category':'Nintendo 64'}]}))
        self.state=BridgeState(self.store,ROOT);self.item=self.state.catalog_by_repo[KYUJO];self.project=port_guides.folder(self.item)
    def file(self,name,elf=True):
        path=self.project/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'\x7fELF' if elf else b'#!/bin/sh\n');path.chmod(0o755);return path
    def test_the_page_offers_the_steps_only_for_ports_without_a_package(self):
        self.assertIn('own',[t['id'] for t in ui_tools.available(self.state,'port',KYUJO)])
        self.assertNotIn('own',[t['id'] for t in ui_tools.available(self.state,'port','web/openpete')])
    def test_every_guide_belongs_to_a_port_that_has_to_be_built(self):
        facts=port_availability.facts()
        for key,value in port_guides.GUIDES.items():self.assertEqual(facts[key]['status'],'build');self.assertTrue(value['packages'] and value['run'])
    def test_the_commands_reach_the_build_with_awkward_paths(self):
        project=self.home/"Mi carpeta $HOME d'or";project.mkdir();rom=self.home/'roms/El "juego" `x`.z64';rom.parent.mkdir();rom.write_bytes(b'x');box=self.home/'bin';box.mkdir()
        # A stand-in for Distrobox that runs what it is given, and for the package manager.
        (box/'distrobox').write_text('#!/bin/sh\n[ "$1" = enter ] || exit 0\nshift 3\nexec "$@"\n');(box/'sudo').write_text('#!/bin/sh\nexit 0\n')
        (project/'build-linux.sh').write_text('#!/bin/sh\nprintf "%s\\n" "$@" > said\npwd >> said\n')
        for f in (*box.iterdir(),project/'build-linux.sh'):f.chmod(0o755)
        subprocess.run(['bash','-c',port_guides.commands(KYUJO,project,str(rom))],check=True,env={**os.environ,'PATH':f'{box}:'+os.environ['PATH']})
        self.assertEqual((project/'said').read_text().splitlines(),['--roms',str(rom.parent),str(project)])
    def test_the_persons_own_copy_goes_into_the_commands(self):
        self.assertFalse(any(f['type']=='raw' for f in ui_tools.form(self.state,'own',KYUJO)['fields']))
        typed=self.home/'x y/a.z64';chosen=ui_tools.form(self.state,'own',KYUJO,{'copy':str(typed)});self.assertIn(str(typed.parent),next(f['content'] for f in chosen['fields'] if f['type']=='raw'))
        rom=self.home/'Emulation/roms/n64/Pokemon Stadium (USA).z64';rom.parent.mkdir(parents=True);rom.write_bytes(b'x')
        form=ui_tools.form(self.state,'own',KYUJO);self.assertIn(str(rom.parent),next(f['content'] for f in form['fields'] if f['type']=='raw'))
    def test_the_finished_game_is_found_among_scripts_and_tools(self):
        for name in ('build-linux.sh','build.sh','tools/recompiler','dist/KyujoTrilogy-Linux/lib/libSDL2.so.0','build/CMakeFiles/3.28/a.out','games/x/setup'):self.file(name)
        self.assertEqual(port_guides.built(KYUJO,self.project),[])
        image=self.file('dist/KyujoTrilogy-x86_64.AppImage');game=self.file('dist/KyujoTrilogy-Linux/KyujoTrilogy');self.assertEqual(port_guides.built(KYUJO,self.project),[game,image])
        other=self.home/'otro';other.mkdir();shutil.copy2(game,other/'MyGame');shutil.copy2(game,other/'unit_test');self.assertEqual([p.name for p in port_guides.built('some/my-game',other)],['MyGame'])
    def test_adding_it_puts_a_playable_game_in_the_library(self):
        game=self.file('dist/KyujoTrilogy-Linux/KyujoTrilogy');ui_tools.run(self.state,'own',KYUJO,'use:'+str(game))
        entry=next(e for e in self.store.load() if e.metadata.get('port_repository')==KYUJO);self.assertEqual(entry.source,str(game))
        self.assertEqual(port_setup.status(self.item,self.store)['state'],'ready');record=ports.records(self.store)[KYUJO];self.assertTrue(record['external_install'])
        self.assertNotIn('own',[t['id'] for t in ui_tools.available(self.state,'port',KYUJO)])
    def test_a_program_chosen_by_hand_anywhere_is_made_runnable_and_added(self):
        path=self.home/'Games/Stadium/Stadium.AppImage';path.parent.mkdir(parents=True);path.write_bytes(b'\x7fELF');path.chmod(0o644)
        with self.assertRaises(ValueError):ui_tools.run(self.state,'own',KYUJO,'add',{'executable':''})
        ui_tools.run(self.state,'own',KYUJO,'add',{'executable':str(path)});self.assertTrue(os.access(path,os.X_OK));self.assertEqual(ports.records(self.store)[KYUJO]['install_path'],str(path.parent))
    def test_a_download_cut_short_leaves_nothing_behind(self):
        cancel=threading.Event();cancel.set()
        real=subprocess.Popen
        with patch.object(port_guides.subprocess,'Popen',lambda *a,**k:real(['sleep','30'])),self.assertRaises(ports.Cancelled):port_guides.download(self.item,lambda _:None,cancel)
        with patch.object(port_guides.subprocess,'Popen',lambda *a,**k:real(['false'])),self.assertRaises(ValueError):port_guides.download(self.item,lambda _:None)
        self.assertEqual(list(self.project.parent.iterdir()),[])

if __name__=='__main__':unittest.main()
