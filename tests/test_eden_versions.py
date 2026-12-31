"""Choosing the Eden version: the file that Steam opens changes, the earlier one is kept, and a bad download changes nothing."""
import hashlib,os,pathlib,tempfile,threading,time,unittest
from unittest.mock import patch
from deck_library import eden_versions as ev,ports,ui_tools
from deck_library.models import Entry,Store
from deck_library.ui_bridge import BridgeState
ROOT=pathlib.Path(__file__).resolve().parents[1]
OLD,NEW=b'\x7fELF old',b'\x7fELF new'
def body(host,tag,name):
    base=f'https://{host}.eden-emu.dev/{tag}/Eden-Linux-'
    return ''.join(f'[Standard]({base}{name}-{b}-gcc-standard.AppImage) [PGO]({base}{name}-{b}-clang-pgo.AppImage) ([zsync]({base}{b}-clang-pgo.AppImage.zsync))\n' for b in ('amd64','steamdeck'))

class EdenVersionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.home=pathlib.Path(temp.name)
        environment=patch.dict(os.environ,{'HOME':str(self.home),'XDG_DATA_HOME':str(self.home/'.local/share')});environment.start();self.addCleanup(environment.stop)
        self.app=self.home/'Applications/Eden.AppImage';self.app.parent.mkdir();self.app.write_bytes(OLD);old=time.time()-100;os.utime(self.app,(old,old))
        log=self.home/'.local/share/eden/log/eden_log.txt';log.parent.mkdir(parents=True);log.write_text('Eden Version: Eden Development Build | v0.2.1-v0.2.1\n')
        config=self.home/'.config/eden';config.mkdir(parents=True);(config/'qt-config.ini').write_text('[Core]\n');save=self.home/'.local/share/eden/nand/user/save/x';save.mkdir(parents=True);(save/'main').write_text('save')
        self.store=Store(self.home/'state');self.store.root.mkdir();self.entry=Entry('Party',[str(self.app),'-g','x'],kind='emulated',platform='Switch',source=str(self.home/'x.nsp'),game_id='0100965017338000');self.store.save([self.entry]);self.entries=self.store.load();self.entry=self.entries[0]
        self.rows=ev.parse([{'tag_name':'v17.276b9eff70','published_at':'2026-12-30T02:50:24+01:00','body':body('nightly','v17.276b9eff70','276b9eff70')}],'nightly','steamdeck')+ev.parse([{'tag_name':'v0.2.1','published_at':'2026-06-01','body':body('stable','v0.2.1','v0.2.1')}],'stable','steamdeck')
        busy=patch.object(ev,'emulator_busy',return_value=False);self.busy=busy.start();self.addCleanup(busy.stop);self.sent=NEW;self.downloads=0
        def download(url,target,limit,progress,cancel):self.downloads+=1;pathlib.Path(target).write_bytes(self.sent)
        patcher=patch.object(ports,'download',download);patcher.start();self.addCleanup(patcher.stop)
    def fetch(self,url,*_):return f'zsync: 0.6\nLength: {len(NEW)}\nSHA-1: {hashlib.sha1(NEW).hexdigest()}\n\n'.encode()+b'\0\xff'
    def use(self,ident,**more):return ev.use(self.store,ident,self.entries,fetch=self.fetch,find=lambda:self.rows,**more)
    def view(self):return {v['id']:v for v in ev.overview(self.store,self.entries,find=lambda:self.rows)['versions']}

    def test_the_deck_build_and_its_check_are_read_from_the_release(self):
        self.assertEqual([r['id'] for r in self.rows],['nightly-276b9eff70','v0.2.1']);self.assertTrue(self.rows[0]['url'].endswith('276b9eff70-steamdeck-clang-pgo.AppImage'));self.assertTrue(self.rows[0]['check'].endswith('Linux-steamdeck-clang-pgo.AppImage.zsync'))
        self.assertEqual(ev.parse([{'tag_name':'v9','body':body('stable','v9','v9').replace('eden-emu.dev','example.com')}],'stable','steamdeck'),[])
    def test_changing_keeps_the_earlier_version_and_going_back_downloads_nothing(self):
        self.assertTrue(self.view()['v0.2.1']['active']);self.use('nightly-276b9eff70')
        self.assertEqual(self.app.read_bytes(),NEW);self.assertTrue(os.access(self.app,os.X_OK));view=self.view();self.assertTrue(view['nightly-276b9eff70']['active']);self.assertTrue(view['v0.2.1']['kept'])
        self.assertEqual([p.name for p in self.app.parent.iterdir()],['Eden.AppImage'])
        saved=next((self.store.root/'eden-backups').iterdir());self.assertEqual((saved/'nand/user/save/x/main').read_text(),'save');self.assertTrue((saved/'config/qt-config.ini').is_file())
        self.use('v0.2.1');self.assertEqual(self.app.read_bytes(),OLD);self.assertEqual(self.downloads,1)
    def test_a_download_that_does_not_match_changes_nothing(self):
        self.sent=b'\x7fELF bad'
        with self.assertRaisesRegex(ValueError,'no coincide'):self.use('nightly-276b9eff70')
        self.assertEqual(self.app.read_bytes(),OLD);self.assertFalse(list(ev.folder(self.store).glob('*.part')));self.assertFalse(self.view()['nightly-276b9eff70']['kept'])
    def test_nothing_changes_while_eden_is_open_or_when_it_is_cancelled(self):
        self.busy.return_value=True
        with self.assertRaisesRegex(ValueError,'Cerrar Eden'):self.use('nightly-276b9eff70')
        self.busy.return_value=False;stop=threading.Event();stop.set()
        with self.assertRaises(ports.Cancelled):self.use('nightly-276b9eff70',cancel=stop)
        self.assertEqual(self.app.read_bytes(),OLD)
    def test_only_a_version_that_is_not_in_use_can_be_deleted(self):
        self.use('nightly-276b9eff70')
        with self.assertRaisesRegex(ValueError,'en uso'):ev.remove(self.store,'nightly-276b9eff70',self.entries)
        ev.remove(self.store,'v0.2.1',self.entries);self.assertFalse(self.view()['v0.2.1']['kept']);self.assertEqual(self.app.read_bytes(),NEW)
    def test_without_a_connection_the_kept_versions_are_still_there(self):
        self.use('nightly-276b9eff70')
        def offline():raise OSError('sin red')
        value=ev.overview(self.store,self.entries,find=offline);self.assertTrue(value['offline']);self.assertEqual({v['id'] for v in value['versions']},{'nightly-276b9eff70','v0.2.1'})
    def test_only_the_last_three_backups_stay(self):
        for _ in range(5):ev.backup(self.store)
        self.assertEqual(len(list((self.store.root/'eden-backups').iterdir())),3)
    def test_the_game_page_warns_about_its_known_error_and_offers_the_change(self):
        state=BridgeState(self.store,ROOT)
        with patch.object(ev,'releases',lambda:self.rows),patch.object(ev,'overview',lambda s,e,c=None:self.overview(s,e,c)):page=ui_tools.form(state,'eden-version-game',self.entry.id)
        self.assertIn('0.2.0 y 0.2.1',page['fields'][0]['text']);listed=page['fields'][-1]['rows'];self.assertEqual([a['id'] for r in listed for a in r['actions']],['use:nightly-276b9eff70'])
        self.assertIn('eden-version',[t['id'] for t in ui_tools.available(state,'app')])
        self.app.unlink();self.assertNotIn('eden-version',[t['id'] for t in ui_tools.available(state,'app')])
    overview=staticmethod(lambda s,e,c,real=ev.overview:real(s,e,c,find=ev.releases))

if __name__=='__main__':unittest.main()
