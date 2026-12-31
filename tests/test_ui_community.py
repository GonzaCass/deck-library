"""The Requests page against the real community service, in memory: ask, answer, read, delete, and the signed-in account."""
import json,pathlib,tempfile,time,unittest
from unittest.mock import patch
from community.server import API,digest
from deck_library.community import Client
from deck_library.models import Entry,Store,atomic_json
from deck_library.ui_community import SERVER,Community

class CommunityPageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=pathlib.Path(self.temp.name);self.api=API(root/'community.db',client_id='public-test');self.api.admins={'owner'}
        with self.api.db() as db:
            db.execute('INSERT INTO tokens VALUES(?,?,?,?)',(digest('owner-token'),'oidc:a:owner','Owner',time.time()+900))
            db.execute('INSERT INTO tokens VALUES(?,?,?,?)',(digest('player-token'),'oidc:a:player','Player',time.time()+900))
        self.player=Community(Store(root/'player'));self.owner=Community(Store(root/'owner'));self.offline=False
        def request(client,path,body=None,token=None):
            if self.offline:raise OSError('sin red')
            path,_,query=path.partition('?')
            try:return self.api.handle('POST' if body is not None else 'GET',path,{},body or {},client.session().get('token') or '','local')
            except (PermissionError,FileNotFoundError) as error:raise ValueError(str(error)) from None
        patcher=patch.object(Client,'request',request);patcher.start();self.addCleanup(patcher.stop);self.addCleanup(self.temp.cleanup)
    def sign_in(self,page,login):atomic_json(page.store.root/'community-session.json',{'server':SERVER,'token':login.lower()+'-token','login':login})
    ask={'category':'emulated','title':'Chrono Trigger','platform':'Otra','details':'Agregar el port'}

    def test_without_an_account_a_request_can_be_sent_but_not_followed(self):
        page=self.player.overview();self.assertEqual((page['account'],page['mine'],page['inbox']),({'login':'','admin':False},[],[]))
        result=self.player.create(self.ask);self.assertRegex(result['id'],'^[0-9a-f]{8}$');self.assertFalse(result['followed'])

    def test_a_request_is_answered_and_the_answer_is_read(self):
        self.sign_in(self.player,'Player');self.sign_in(self.owner,'Owner')
        identifier=self.player.create(self.ask)['id']
        inbox=self.owner.overview();self.assertTrue(inbox['account']['admin']);self.assertEqual((inbox['pending'],inbox['inbox'][0]['id'],inbox['inbox'][0]['login']),(1,identifier,'Player'))
        self.owner.answer(identifier,'fixed','Ya está en la lista.')
        self.assertEqual(self.owner.overview()['pending'],0)
        mine=self.player.overview();self.assertEqual(mine['unread'],1);row=mine['mine'][0];self.assertEqual(row['replies'][-1],{**row['replies'][-1],'state':'fixed','note':'Ya está en la lista.'})
        self.player.mark_read(identifier,row['updated']);self.assertEqual(self.player.overview()['unread'],0)
        self.owner.delete(identifier);self.assertEqual(self.owner.overview()['inbox'],[])

    def test_only_the_server_decides_who_gets_the_inbox(self):
        self.sign_in(self.player,'Player');self.player.create(self.ask);atomic_json(self.player.store.root/'community-session.json',{'server':SERVER,'token':'player-token','login':'Owner'})
        page=self.player.overview();self.assertFalse(page['account']['admin']);self.assertEqual(page['inbox'],[])
        with self.assertRaises(ValueError):self.player.answer('0'*8,'fixed','')

    def test_incomplete_requests_are_explained_before_sending(self):
        for change in ({'title':''},{'details':''},{'category':'port','repository':'ejemplo'},{'details':'https://ejemplo.com/juego.iso'}):
            with self.subTest(change),self.assertRaises(ValueError):self.player.create({**self.ask,**change})
        with self.assertRaisesRegex(ValueError,'estado'):self.owner.answer('0'*8,'otro','')
        with self.assertRaises(ValueError):self.owner.delete('../me')

    def test_without_a_connection_the_page_still_opens(self):
        self.sign_in(self.player,'Player');self.offline=True
        page=self.player.overview();self.assertIn('No se pudo conectar',page['error']);self.assertEqual(page['account']['login'],'Player')

    def test_sign_in_waits_for_the_browser_and_can_be_cancelled(self):
        start={'wait_key':'k','user_code':'ABCD','verification_uri':'https://auth.example/device','verification_uri_complete':'https://auth.example/device?user_code=ABCD','interval':1}
        with patch.object(Client,'start',return_value=start):value=self.player.start_login()
        self.assertEqual((value['code'],value['interval']),('ABCD',5));self.assertIn('user_code=ABCD',value['link']);self.assertNotIn('ABCD',value['address'])
        with patch.object(Client,'poll',return_value={'state':'pending'}):self.assertEqual(self.player.poll_login()['state'],'waiting')
        def connected(client,key):self.sign_in(self.player,'Player');return {'state':'connected'}
        with patch.object(Client,'poll',connected):self.assertEqual(self.player.poll_login()['account'],{'login':'Player','admin':False})
        self.assertEqual(self.player.poll_login(),{'state':'idle'})
        self.assertEqual(self.player.logout()['account']['login'],'');self.assertFalse((self.player.store.root/'community-session.json').exists())

    def test_a_report_is_shown_before_it_can_be_sent_and_hides_personal_data(self):
        entry=Entry('Celeste',['/home/deck/ports/celeste'],source='/home/deck/ports/celeste');self.player.store.save([entry])
        with self.assertRaisesRegex(ValueError,'revisar'):self.player.send_report()
        value=self.player.prepare_report({'title':'No abre','description':'Escribir a persona@example.com sobre /home/persona/juego','game':entry.id,'logs':True})
        self.assertNotIn('persona@example.com',value['content']);self.assertNotIn('/home/persona',value['content']);self.assertIn('Celeste',value['content'])
        saved=pathlib.Path(self.player.export_report(str(pathlib.Path(self.temp.name)/'out'))['path']);self.assertTrue(saved.is_file())
        identifier=self.player.send_report()['id'];self.assertTrue(identifier)
        self.sign_in(self.owner,'Owner');row=self.owner.overview()['inbox'][0];self.assertEqual(row['category'],'report')
        self.assertIn('No abre',json.dumps(json.loads(self.owner.diagnostic(row['id'])['content']),ensure_ascii=False))
    def test_a_crash_is_offered_until_its_report_is_sent(self):
        from deck_library import runtime
        entry=Entry('Party',['/bin/false']);store=self.player.store;store.save([entry]);self.assertEqual(runtime.launch(entry,store,notify=False),1)
        self.assertTrue(runtime.last_run(entry,store)['crashed'])
        self.player.prepare_report({'title':'Party: se cierra','description':'Al entrar al tablero','game':entry.id,'logs':True});identifier=self.player.send_report()['id']
        self.assertEqual(runtime.last_run(entry,store)['reported'],identifier)
        runtime.launch(Entry('Party',['/bin/true'],id=entry.id),store,notify=False);self.assertFalse(runtime.last_run(entry,store)['crashed'])
    def test_a_failed_task_reaches_the_inbox_with_its_log(self):
        from deck_library import bug_report
        job={'repository':'someone/port','name':'Celeste','status':'error','kind':'update','message':'No se pudo preparar.','reason':'exit 1 at /home/persona/ports','tag':'v2','from_tag':'v1','log':[[3,'Preparando el juego'],[70,'exit 1']]}
        self.assertTrue(self.player.send(bug_report.for_job(job))['id']);self.sign_in(self.owner,'Owner');row=self.owner.overview()['inbox'][0]
        self.assertEqual((row['category'],row['title']),('report','Celeste: falló la actualización'));self.assertIn('v1 → v2',row['details']);self.assertNotIn('persona',row['details'])
        self.assertIn('1:10 exit 1',json.loads(self.owner.diagnostic(row['id'])['content'])['files'][0]['text'])

if __name__=='__main__':unittest.main()
