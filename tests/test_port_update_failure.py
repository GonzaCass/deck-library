"""An update that cannot be prepared: the earlier version comes back, the update stays pending and the error can be reported."""
import hashlib,json,pathlib,tempfile,time,unittest
from unittest.mock import patch
from deck_library import bug_report,i18n,port_setup,ports,ui_bridge,updates
from deck_library.models import Store

REPO='someone/kit-recomp'
OLD,NEW=b'A'*ports.BIOS_SIZE,b'B'*ports.BIOS_SIZE
SHA=lambda data:hashlib.sha256(data).hexdigest()

def kit(folder,bios,name='SCPH1001'):
    (folder/'psxrecomp/bios').mkdir(parents=True,exist_ok=True)
    (folder/'game.toml').write_text(f'[recompiler]\nbios_config = "psxrecomp/bios/{name}.toml"\n')
    (folder/f'psxrecomp/bios/{name}.toml').write_text(f'[program.image]\nsha256 = "{SHA(bios)}"\n')

class UpdateFailureTests(unittest.TestCase):
    def setUp(self):
        before=i18n.language();i18n.set_language('es');self.addCleanup(i18n.set_language,before)
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=pathlib.Path(temp.name);self.home=self.root/'home';self.store=Store(self.root/'state');self.store.root.mkdir(parents=True)
        for target,name,value in ((ui_bridge.BridgeState,'_autostart_deckstop_receiver',None),(ports,'ports_root',lambda home=None:self.home/'ports'),(ui_bridge,'_fetch_port_icon',lambda *a:'')):
            starter=patch.object(target,name,**({'new':value} if value else {}));starter.start();self.addCleanup(starter.stop)
        self.folder=self.home/'ports/Kit';self.install(self.folder,'v1',OLD,True);(self.folder/'saves').mkdir();(self.folder/'saves/card1.mcd').write_text('partida')
        self.write(self.record('v1',OLD,True))
        self.row={'name':'Kit','repository':REPO,'installed':'v1','latest':'v2','page':'https://github.com/'+REPO}
        (self.store.root/'updates.json').write_text(json.dumps({'catalog':[self.row],'ports':[],'checked':time.time()}))
    def record(self,tag,bios,configured):
        return {'repository':REPO,'name':'Kit','folder':'Kit','install_path':str(self.folder),'tag':tag,'executable':'Kit','setup':'kit','sandbox':True,'bios':{'name':'b','sha256':[SHA(bios)]},'configured':configured,'args':[],'env':{}}
    def install(self,folder,tag,bios,configured):
        folder.mkdir(parents=True);(folder/'Kit').write_bytes(b'\x7fELF');kit(folder,bios);(folder/'.deck-library-port.json').write_text(json.dumps(self.record(tag,bios,configured)))
    def write(self,record):(self.store.root/'ports.json').write_text(json.dumps({REPO:record}))
    def update(self,finish):
        def install(item,store,root,progress,**options):
            old=root/'.deck-library-replaced'/('Kit-'+time.strftime('%Y%m%dT%H%M%S'));old.parent.mkdir(exist_ok=True);self.folder.rename(old)
            self.install(self.folder,'v2',NEW,False);record=self.record('v2',NEW,False);self.write(record);return record
        state=ui_bridge.BridgeState(self.store,pathlib.Path(__file__).resolve().parent.parent)
        with patch.object(ports,'install',install),patch.object(port_setup,'finish',finish),patch('deck_library.port_removal.in_use',return_value=False):
            state.install_port(REPO)
            for _ in range(300):
                if state.job_list()[0]['status']!='running':break
                time.sleep(.02)
        return state,state.job_detail(REPO)

    def test_a_failed_update_brings_the_earlier_version_back_and_stays_pending(self):
        def finish(*a,**k):updates.cached(self.store);raise RuntimeError('profile declares sha256\nbut the file hashes to another')
        state,job=self.update(finish)
        self.assertEqual(job['status'],'error');self.assertIn('Se volvió a la anterior',job['message']);self.assertIn('another',job['reason']);self.assertIn('but the file hashes to another',[t for _,t in job['log']])
        record=ports.records(self.store)[REPO];self.assertEqual((record['tag'],record['configured']),('v1',True))
        self.assertEqual((self.folder/'saves/card1.mcd').read_text(),'partida');self.assertEqual(list((self.home/'ports/.deck-library-replaced').iterdir()),[])
        item=state.updates_cache['items'][0];self.assertEqual((item['installed'],item['latest'],item['failed']),('v1','v2',True))
        self.assertTrue(state.update_failed(self.row));self.assertFalse(state.update_failed({**self.row,'latest':'v3'}))
        with patch.object(ui_bridge,'__version__','99.0'):self.assertFalse(state.update_failed(self.row))
    def test_cancelling_the_preparation_also_brings_it_back(self):
        def finish(*a,**k):raise ports.Cancelled()
        state,job=self.update(finish)
        self.assertEqual(job['status'],'cancelled');self.assertEqual(ports.records(self.store)[REPO]['tag'],'v1');self.assertEqual(len(state.updates_cache['items']),1);self.assertFalse(state.updates_cache['items'][0]['failed'])
    def test_an_update_that_works_leaves_the_list(self):
        def finish(*a,**k):self.write(self.record('v2',NEW,True));return {'state':'ready'}
        state,job=self.update(finish);self.assertEqual(job['status'],'done');self.assertEqual(state.updates_cache['items'],[]);self.assertEqual(ports.records(self.store)[REPO]['tag'],'v2')
    def test_an_update_waiting_for_a_file_is_still_pending(self):
        state,job=self.update(lambda *a,**k:{'state':'needs_files'});self.assertEqual(job['status'],'needs_files')
        self.assertEqual([(i['installed'],i['latest']) for i in state.updates_cache['items']],[('v1','v2')])
    def test_a_version_an_older_app_left_unprepared_is_offered_again(self):
        old=self.home/'ports/.deck-library-replaced/Kit-20260101T000000';old.parent.mkdir();self.folder.rename(old);self.install(self.folder,'v2',NEW,False);self.write(self.record('v2',OLD,False))
        self.assertEqual([(r['installed'],r['latest']) for r in updates.cached(self.store)['catalog']],[('v1','v2')])
        self.write(self.record('v2',OLD,True));self.assertEqual(updates.cached(self.store)['catalog'],[])
    def test_the_bios_is_the_one_each_version_declares(self):
        self.assertEqual(ports.kit_bios(self.folder)['sha256'],[SHA(OLD)])
        self.write(self.record('v1',NEW,True));self.assertEqual(ports.refresh_kit(self.store,REPO)['bios']['sha256'],[SHA(OLD)]);self.assertEqual(ports.records(self.store)[REPO]['bios']['sha256'],[SHA(OLD)])
        (self.folder/'game.toml').write_text('[recompiler]\nbios_config = "../../../secret.toml"\n');self.assertIsNone(ports.kit_bios(self.folder))
        (self.folder/'project-manifest.toml').write_text(f'[bios]\nprofile = "SCPH1001"\nsha256 = "{SHA(NEW)}"\n');self.assertEqual(ports.kit_bios(self.folder),{'name':'SCPH1001','sha256':[SHA(NEW)]})
    def test_the_error_is_reported_once_without_personal_paths(self):
        def finish(*a,**k):raise RuntimeError('failed at /home/someone/ports/Kit token=abc123')
        state,_=self.update(finish);shown=state.job_report(REPO)['content'];self.assertNotIn('someone/ports',shown);self.assertNotIn('abc123',shown)
        for wanted in ('falló la actualización','v1 → v2','task.log'):self.assertIn(wanted,shown)
        with patch.object(state.community,'send',return_value={'id':'r1','followed':False}) as send:
            self.assertEqual(state.job_report(REPO,True)['id'],'r1');state.job_report(REPO,True);send.assert_called_once();bug_report.validate_report(send.call_args[0][0]);self.assertEqual(json.loads(shown),send.call_args[0][0])
        self.assertEqual(state.job_list()[0]['reported'],'r1')
    def test_a_long_log_still_fits_in_a_report(self):
        job={'repository':REPO,'name':'Kit','status':'error','message':'x','reason':'ñ'*600,'kind':'update','log':[[i,'ñ'*300] for i in range(240)]}
        value=bug_report.for_job(job);self.assertLessEqual(len(value['files'][0]['text']),bug_report.MAX_LOG)

if __name__=='__main__':unittest.main()
