"""Choosing a published version of a port: it is installed, it stays, and the latest can be taken again."""
import json,pathlib,tempfile,time,unittest
from unittest.mock import patch
from deck_library import i18n,port_setup,ports,ui_bridge,ui_tools,updates
from deck_library.models import Store

REPO='someone/game-port';API='https://api.github.com/repos/'+REPO+'/releases'
def release(tag,name='Game-linux-x86_64.AppImage',**more):
    return {'tag_name':tag,'published_at':'2026-0'+tag[1]+'-01T00:00:00Z','html_url':'https://github.com/x','assets':[{'name':name,'browser_download_url':'https://github.com/'+tag,'size':4}],**more}
RELEASES=[release('v5',draft=True),release('v4',prerelease=True),release('v3'),release('v2'),release('v1','source.txt')]

class ChoiceTests(unittest.TestCase):
    def setUp(self):
        before=i18n.language();i18n.set_language('es');self.addCleanup(i18n.set_language,before)
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.home=pathlib.Path(temp.name);self.store=Store(self.home/'state');self.store.root.mkdir();self.asked=[]
        def get(url):
            self.asked.append(url)
            if url.endswith('/latest'):return RELEASES[2]
            if '/tags/' in url:return next(r for r in RELEASES if r['tag_name']==url.rsplit('/',1)[1])
            return RELEASES
        self.get=get;install,versions=ports.install,ports.versions
        def download(url,target,**k):pathlib.Path(target).write_bytes(b'\x7fELF')
        for place,name,value in ((ui_bridge.BridgeState,'_autostart_deckstop_receiver',lambda *a:None),(ports,'ports_root',lambda home=None:self.home/'ports'),(ui_bridge,'_fetch_port_icon',lambda *a:''),(ports,'download',download),
            (ports,'install',lambda *a,**k:install(*a,get=get,**k)),(ports,'versions',lambda item,store=None:versions(item,store,get)),(port_setup,'readme',lambda *a,**k:''),(ui_bridge.ui_jobs,'notify',lambda *a:None)):
            starter=patch.object(place,name,value);starter.start();self.addCleanup(starter.stop)
        for name in ('in_use',):
            starter=patch('deck_library.port_removal.'+name,return_value=False);starter.start();self.addCleanup(starter.stop)
        self.state=ui_bridge.BridgeState(self.store,pathlib.Path(__file__).resolve().parent.parent)
    def wait(self):
        for _ in range(300):
            job=self.state.job_detail(REPO)
            if job['status']!='running':return job
            time.sleep(.02)
        self.fail('no terminó')
    def go(self,**options):self.state.install_port(REPO,**options);return self.wait()
    def use(self,name):return ui_tools.run(self.state,'version',REPO,name)['job']
    def record(self):return ports.records(self.store)[REPO]
    def rows(self):return {r['title']:r for f in ui_tools.form(self.state,'version',REPO)['fields'] if f['type']=='rows' for r in f['rows']}

    def test_only_versions_that_can_be_installed_are_offered(self):
        self.assertEqual([(v['tag'],v['latest'],v['preview']) for v in ports.versions({'name':'Game','repository':REPO})],[('v4',False,True),('v3',True,False),('v2',False,False)])
        self.assertEqual(ports.versions({'name':'x','repository':'web/openpete','web':{'kind':'openpete'}}),[])
        rows=self.rows();self.assertEqual(rows['v3']['note'],'Última');self.assertEqual([a['id'] for r in rows.values() for a in r['actions']],['use:v4','latest','use:v2'])
    def test_a_chosen_version_is_installed_and_stays_until_the_latest_is_taken(self):
        self.assertEqual(self.go()['status'],'done');self.assertEqual(self.record()['tag'],'v3');self.assertNotIn('held',self.record())
        folder=ports.folder_for(self.record());(folder/'saves').mkdir();(folder/'saves/one.sav').write_text('partida')
        job=self.use('use:v2');self.assertEqual((job['repository'],job['version']),(REPO,'v2'));self.assertEqual(self.wait()['status'],'done')
        self.assertEqual((self.record()['tag'],self.record()['held']),('v2',True));self.assertEqual((folder/'saves/one.sav').read_text(),'partida')
        self.assertEqual(self.rows()['v2']['actions'],[]);self.assertTrue(self.rows()['v2']['ok'])
        self.assertEqual(ports.installed_updates(self.store,self.get),[])
        (self.store.root/'updates.json').write_text(json.dumps({'catalog':[{'name':'Game','repository':REPO,'installed':'v2','latest':'v3'}],'ports':[]}));self.assertEqual(updates.cached(self.store)['catalog'],[])
        time.sleep(1.1)  # each version set aside is named after its second
        self.use('latest');job=self.wait();self.assertEqual(job['status'],'done',job['message']);self.assertEqual(self.record()['tag'],'v3');self.assertNotIn('held',self.record())
    def test_a_chosen_version_whose_folder_is_gone_comes_back_the_same(self):
        import shutil
        self.go(version='v2');shutil.rmtree(ports.folder_for(self.record()));self.go();self.assertEqual((self.record()['tag'],self.record()['held']),('v2',True))
    def test_a_chosen_version_that_fails_leaves_the_installed_one(self):
        self.go()
        with patch.object(port_setup,'finish',side_effect=RuntimeError('no compila')):job=self.go(version='v2')
        self.assertEqual(job['status'],'error');self.assertIn('Se volvió a la que estaba instalada',job['message']);self.assertEqual(job['version'],'v2');self.assertEqual(self.record()['tag'],'v3');self.assertNotIn('held',self.record())
    def test_the_tag_cannot_change_the_address(self):
        with self.assertRaises(StopIteration):ports.install({'name':'Game','repository':REPO},self.store,self.home/'ports',tag='../../other/x?y')
        self.assertEqual(self.asked[-1],API+'/tags/..%2F..%2Fother%2Fx%3Fy')

if __name__=='__main__':unittest.main()
