"""Tools of the new interface: each one opens, and the ones that change something do it."""
import json,os,pathlib,re,tempfile,threading,time,unittest
from unittest.mock import patch
from deck_library import ports,ui_tools
from deck_library.installations import settings
from deck_library.models import Entry,Store,atomic_json
from deck_library.ui_bridge import BridgeState,_localized_form

ROOT=pathlib.Path(__file__).resolve().parent.parent
FIELD_TYPES={'info','heading','raw','rows','link','file','folder','select','pills','text','secret','number','area','code','switch','checks','paths','images','hidden'}

class ToolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.home=pathlib.Path(self.temp.name)/'home';self.home.mkdir();self.addCleanup(self.temp.cleanup)
        environment=patch.dict(os.environ,{'HOME':str(self.home),'XDG_DATA_HOME':str(self.home/'.local/share')});environment.start();self.addCleanup(environment.stop)
        self.store=Store(self.home/'state');self.game=self.home/'juego.sh';self.game.write_text('#!/bin/sh\n');self.game.chmod(0o755)
        rom=self.home/'roms/Mario [0100000000010000][v0].xci';rom.parent.mkdir();rom.write_bytes(b'x')
        self.port=Entry('Celeste',[str(self.game)],source=str(self.game));self.rom=Entry('Mario',['/usr/bin/true','-g',str(rom)],'emulated','Switch',str(rom),game_id='0100000000010000')
        self.store.save([self.port,self.rom]);self.state=BridgeState(self.store,ROOT)
    def form(self,tool,target='',values=None):return ui_tools.form(self.state,tool,target,values)
    def run_tool(self,tool,action,target='',**values):return ui_tools.run(self.state,tool,target,action,values)
    def job(self,tool,action,target='',**values):
        job=ui_tools.run(self.state,tool,target,action,values,background=True)['job']
        for _ in range(200):
            if job['status']!='running':return job
            time.sleep(.02)
        self.fail('no terminó')
    def install(self,repository='ejemplo/juego'):
        folder=self.home/'ports/Juego';folder.mkdir(parents=True);(folder/'juego.sh').write_text('#!/bin/sh\n');(folder/'otro.sh').write_text('#!/bin/sh\n')
        record={'repository':repository,'name':'Juego','folder':'Juego','tag':'v1','runtime':'linux','executable':'juego.sh','configured':True}
        atomic_json(folder/'.deck-library-port.json',record);atomic_json(self.store.root/'ports.json',{repository:record})
        self.state.catalog_by_repo[repository.lower()]=ports.clean({'repository':repository,'name':'Juego'});return folder

    def test_every_tool_opens_with_fields_the_interface_can_draw(self):
        self.install();self.state.community.client()
        everything=[]
        with patch('deck_library.steam.find_accounts',return_value=[]),patch('deck_library.community.Client.search',return_value=[]),patch.object(ports,'versions',return_value=[]):
            for scope,target in (('app',''),('game',self.port.id),('game',self.rom.id),('port','ejemplo/juego')):
                offered=ui_tools.available(self.state,scope,target);self.assertTrue(offered,scope)
                for card in offered:
                    with self.subTest(scope=scope,tool=card['id']):
                        value=_localized_form(self.form(card['id'],target));json.dumps(value);everything.append(card['id'])
                        self.assertTrue(value['label'] and value['group']);self.assertTrue(value['fields'],'una herramienta vacía')
                        for item in value['fields']:self.assertIn(item['type'],FIELD_TYPES)
                        keys=[i['key'] for i in value['fields'] if i.get('key')];self.assertEqual(len(keys),len(set(keys)))
        self.assertGreater(len(set(everything)),30)

    def test_tools_only_appear_where_they_apply(self):
        names=lambda target:{t['id'] for t in ui_tools.available(self.state,'game',target)}
        self.assertIn('content',names(self.rom.id));self.assertNotIn('content',names(self.port.id));self.assertNotIn('gtaiv',names(self.port.id));self.assertNotIn('steam-remove',names(self.port.id))
        with self.assertRaises(KeyError):ui_tools.available(self.state,'game','no-existe')
        with self.assertRaises(ValueError):ui_tools.available(self.state,'otra')

    def test_add_and_edit_a_game(self):
        with self.assertRaisesRegex(ValueError,'Elegir el juego'):self.run_tool('add-game','save',kind='port')
        other=self.home/'otro.sh';other.write_text('x');result=self.run_tool('add-game','save',kind='port',source=str(other),name='Otro')
        added=next(e for e in self.store.load() if e.id==result['open_game']);self.assertEqual((added.name,added.command),('Otro',[str(other)]))
        self.run_tool('edit','save',added.id,kind='custom',command='/usr/bin/env FOO=1 juego',name='Otro nombre')
        edited=next(e for e in self.store.load() if e.id==added.id);self.assertEqual((edited.name,edited.command),('Otro nombre',['/usr/bin/env','FOO=1','juego']));self.assertEqual(len(self.store.load()),3)

    def test_a_repository_joins_the_catalogue_and_can_leave_it(self):
        release={'tag_name':'v1','assets':[{'name':'juego-linux.tar.gz','browser_download_url':'https://github.com/a/b/releases/download/v1/juego-linux.tar.gz','size':10}]}
        with patch('deck_library.ports.release_for',return_value=release):
            self.assertEqual(self.run_tool('add-repository','save',repository='https://github.com/autor-propio/mi-port',name='Mi port')['open_port'],'autor-propio/mi-port')
        self.assertIn('autor-propio/mi-port',self.state.catalog_by_repo)
        self.run_tool('add-repository','remove:autor-propio/mi-port');self.assertNotIn('autor-propio/mi-port',self.state.catalog_by_repo)
        with self.assertRaisesRegex(ValueError,'Dirección'):self.run_tool('add-repository','save',repository='nada')

    def test_preferences_are_saved_without_losing_the_others(self):
        self.run_tool('covers','save',provider='steamgriddb',key='clave');self.run_tool('update-options','save',check_updates=True,auto_update=False,auto_update_ports=True,catalog_auto=True,community_ratings=False)
        value=settings(self.store);self.assertEqual((value['steamgriddb_key'],value['auto_update'],value['auto_update_ports'],value['community_ratings']),('clave',False,True,False))
        shown=json.dumps(self.form('covers'));self.assertNotIn('"clave"',shown)
        self.run_tool('covers','forget');self.assertEqual(settings(self.store)['steamgriddb_key'],'')

    def test_folders_are_saved_and_searched(self):
        with patch.object(self.state,'rescan_library',return_value={'added':2,'total':4}) as scan:
            result=self.run_tool('folders','save',rom_roots=['~/mis roms','~/mis roms'],**{'emulator:eden':'/opt/eden'})
        scan.assert_called_once();value=settings(self.store);self.assertEqual(value['rom_roots'],[str(self.home/'mis roms')]);self.assertEqual(value['emulators'],{'eden':['/opt/eden']});self.assertIn('2 juegos nuevos',result['message'])

    def test_long_work_runs_as_a_job_and_reports_its_error(self):
        iso=self.home/'juego.iso';iso.write_bytes(b'no es una iso');job=self.job('extract-iso','extract',source=str(iso),root=str(self.home/'out'))
        self.assertEqual(job['status'],'error');self.assertTrue(job['message']);self.assertEqual(job['repository'],'tool:extract-iso:');self.assertEqual(iso.read_bytes(),b'no es una iso')
        with patch('deck_library.iso_import.extract_folder',return_value={'path':'/x/juego','files':3,'size':1024**3}) as extract:job=self.job('extract-iso','extract',source=str(iso),root=str(self.home/'out'))
        self.assertEqual(job['status'],'done');self.assertIn('3 archivos',job['message']);extract.assert_called_once()

    def test_steam_changes_go_through_the_safe_queue(self):
        account=self.home/'steam/userdata/1/config'
        with patch('deck_library.steam.find_accounts',return_value=[account]),patch('deck_library.service.queue_entries',return_value={'state':'pending'}) as add,patch('deck_library.runtime.diagnostics',return_value=([],'')):
            result=self.run_tool('steam-many','save',games=[self.port.id])
        self.assertEqual([e.id for e in add.call_args.args[0]],[self.port.id]);self.assertIn('al cerrar Steam',result['message'])
        entries=self.store.load();entries[0].metadata.update(steam_appid=77,steam_account=str(account));self.store.save(entries)
        with patch('deck_library.service.queue_removals',return_value={'state':'pending'}) as remove:self.run_tool('steam-remove','remove',self.port.id)
        self.assertEqual((remove.call_args.args[0],remove.call_args.args[1]),([77],account))

    def test_deleting_a_game_needs_the_box_and_the_files_that_were_shown(self):
        source=pathlib.Path(self.rom.source);form=self.form('delete',self.rom.id);self.assertIn(str(source),json.dumps(form['fields'],ensure_ascii=False))
        signature=next(f['value'] for f in form['fields'] if f.get('key')=='signature')
        with self.assertRaisesRegex(ValueError,'casilla'):self.run_tool('delete','delete',self.rom.id,signature=signature)
        with self.assertRaisesRegex(ValueError,'cambiaron'):self.run_tool('delete','delete',self.rom.id,signature='otra',sure=True)
        self.assertTrue(source.is_file())
        self.assertTrue(self.run_tool('delete','delete',self.rom.id,signature=signature,sure=True)['gone']);self.assertFalse(source.exists());self.assertEqual([e.id for e in self.store.load()],[self.port.id])

    def test_port_program_and_recoverable_uninstall(self):
        folder=self.install();self.assertIn('otro.sh',json.dumps(self.form('program','ejemplo/juego')))
        self.run_tool('program','use:otro.sh','ejemplo/juego');self.assertEqual(ports.records(self.store)['ejemplo/juego']['executable'],'otro.sh')
        with self.assertRaises(ValueError):self.run_tool('program','file','ejemplo/juego',file=str(self.game))
        self.assertTrue(self.run_tool('uninstall','uninstall','ejemplo/juego')['gone']);self.assertFalse(folder.exists());self.assertTrue(list((self.home/'ports/.deck-library-removed').glob('Juego-*/juego.sh')));self.assertEqual(ports.records(self.store),{})

    def test_a_cover_from_a_file_and_profile_export(self):
        image=self.home/'tapa.png';image.write_bytes(b'\x89PNG\r\n\x1a\n'+b'0'*20);self.run_tool('cover-file','save',self.port.id,file=str(image))
        self.assertTrue(pathlib.Path(self.store.load()[0].cover).is_file())
        with self.assertRaisesRegex(ValueError,'PNG'):self.run_tool('cover-file','save',self.port.id,file=str(self.game))
        bad=self.home/'mal.json';bad.write_text('{}')
        with self.assertRaises(ValueError):self.run_tool('profile-files','import',self.port.id,file=str(bad))

    def test_there_is_no_way_back_to_the_old_interface(self):
        for path in [ROOT/'deck_library/ui_bridge.py',ROOT/'launch.sh',*(ROOT/'deck-ui/src').glob('*.ts*')]:
            text=path.read_text(encoding='utf-8');self.assertIsNone(re.search(r'openClassic|open-classic|ui_mode|UI_MODE|cl[aá]sica anterior',text),path.name)

if __name__=='__main__':unittest.main()
