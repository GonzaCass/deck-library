"""Ports with nothing to install say so before trying, and offer what does work."""
import json,pathlib,sys,tempfile,time,unittest
from unittest.mock import patch
from deck_library import port_availability,ports
from deck_library.models import Store
from deck_library.ui_bridge import BridgeState,_catalog_page
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
import port_availability as writer

def state(root,apps):
    store=Store(pathlib.Path(root)/'state');store.root.mkdir(parents=True)
    (store.root/'catalog-ports.json').write_text(json.dumps({'apps':apps}));return BridgeState(store,ROOT)
class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.apps=[{'name':'Phone','repository':'some/phone','release_at':100},{'name':'Kept','repository':'some/kept'},{'name':'Fine','repository':'some/fine'}]
        self.state=state(temp.name,self.apps)
        facts={'some/phone':{'status':'systems','systems':['Linux ARM'],'seen_at':100,'alt':'some/fine'},'some/kept':{'status':'earlier','use':'v1','tag':'v2','seen_at':0}}
        patcher=patch.object(port_availability,'facts',return_value=facts);patcher.start();self.addCleanup(patcher.stop)
    def item(self,name):return self.state.catalog_by_repo['some/'+name]
    def test_the_reason_and_the_other_port_of_the_game_are_given(self):
        self.assertEqual(self.state.port_detail('some/phone')['availability'],{'status':'systems','systems':['Linux ARM'],'alternative':{'repository':'some/fine','name':'Fine'}})
        self.assertIsNone(self.state.port_detail('some/fine')['availability'])
    def test_a_newer_release_in_the_catalogue_ends_the_warning(self):
        self.assertIsNone(self.state.availability({**self.item('phone'),'release_at':200}));self.assertIsNotNone(self.state.availability({**self.item('phone'),'release_at':50}))
    def test_a_package_published_since_ends_the_warning_and_is_asked_once(self):
        with patch.object(ports,'versions',side_effect=OSError):self.assertIsNotNone(self.state.check_availability('some/phone')['availability'])
        with patch.object(ports,'versions',return_value=[{'tag':'v1','latest':False}]) as asked:
            self.state.check_availability('some/kept');self.assertEqual(self.state.check_availability('some/kept')['availability']['use'],'v1');self.assertEqual(asked.call_count,1)
        with patch.object(ports,'versions',return_value=[{'tag':'v3','latest':True}]):self.assertIsNone(self.state.check_availability('some/phone')['availability'])
    def test_installable_only_keeps_earlier_versions_and_what_is_installed(self):
        items=[self.item(n) for n in ('phone','kept','fine')];page=lambda installed:[x['name'] for x in _catalog_page(items,installed,show='installable',blocked=self.state.availability)[1]]
        self.assertEqual(page(set()),['Kept','Fine']);self.assertEqual(page({'some/phone'}),['Phone','Kept','Fine'])
    def test_a_project_without_packages_is_not_reported_as_an_error(self):
        def nothing(*_):raise ports.NoPackage('Sin paquete compatible')
        self.state._port_job(self.item('fine'),nothing,'x')
        for _ in range(100):
            if self.state.jobs['some/fine']['status']!='running':break
            time.sleep(.02)
        self.assertTrue(self.state.jobs['some/fine']['no_report'])
        with self.assertRaises(ValueError):self.state.job_report('some/fine',True)
    def test_files_are_told_apart_by_their_names(self):
        for names,expected in ((['a.apk','SHA256SUMS'],{'status':'systems','systems':['Android']}),(['g-linux-arm64.tar.gz','g.dmg'],{'status':'systems','systems':['Linux ARM','Mac']}),(['Game-Setup.exe','g.apk'],{'status':'installer'}),(['g.zip','g.apk'],{'status':'files'}),(['g-source.zip'],{'status':'source'})):
            self.assertEqual(writer.classify(names,True),expected)
        self.assertEqual(writer.classify([],False),{'status':'none'})
class PublishedFactsTests(unittest.TestCase):
    def test_every_entry_can_be_explained(self):
        found=json.loads((ROOT/'catalog/port-availability.json').read_text(encoding='utf-8'))['ports'];self.assertGreater(len(found),300)
        for key,value in found.items():
            self.assertEqual(key,key.lower());self.assertTrue(str(value.get('url','https://')).startswith('https://'),key)
            if value['status']=='earlier':self.assertTrue(value['use'] and value['tag'],key)
            if value['status']=='systems':self.assertTrue(value['systems'],key)
            if value['status'] in ('web','build'):self.assertTrue(value['url'],key)
            if value['status']=='moved':self.assertTrue(value.get('url') or value.get('alt'),key)
            self.assertNotEqual(value.get('alt','').lower(),key);self.assertNotIn(value.get('alt','').lower(),found,key)

if __name__=='__main__':unittest.main()
