"""The real bridge process: every local route answers, only with the session token, and files are served only when they are covers or UI assets."""
import json,os,pathlib,subprocess,sys,tempfile,unittest,urllib.error,urllib.parse,urllib.request

ROOT=pathlib.Path(__file__).resolve().parent.parent

class BridgeRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();base=pathlib.Path(cls.temp.name)
        cls.home=base/'home';cls.home.mkdir();cls.static=base/'ui';cls.static.mkdir()
        (cls.static/'index.html').write_text('<!doctype html><title>ui</title>');(base/'ui-private').mkdir();(base/'ui-private/secret.txt').write_text('no')
        cls.cover=base/'cover.png';cls.cover.write_bytes(b'\x89PNG\r\n\x1a\nfake')
        cls.secret=cls.home/'prod.keys';cls.secret.write_text('secret')
        env={**os.environ,'HOME':str(cls.home),'PYTHONDONTWRITEBYTECODE':'1','DECK_LIBRARY_LANG':'es'}
        cls.process=subprocess.Popen([sys.executable,str(ROOT/'app.py'),'bridge','--demo','--data-dir',str(base/'state'),'--static',str(cls.static)],
                                     cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        line=cls.process.stdout.readline()
        handshake=json.loads(line);cls.port,cls.token=handshake['port'],handshake['token']
    @classmethod
    def tearDownClass(cls):
        cls.process.terminate();cls.process.wait(10);cls.process.stdout.close();cls.temp.cleanup()

    def call(self,path,body=None,token=True,raw=False):
        url=f'http://127.0.0.1:{self.port}{path}';headers={'Content-Type':'application/json'}
        if token:headers['X-Deck-Token']=self.token
        request=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers,method='POST' if body is not None else 'GET')
        try:
            with urllib.request.urlopen(request,timeout=30) as response:
                data=response.read();return response.status,(data if raw else json.loads(data))
        except urllib.error.HTTPError as error:
            data=error.read();return error.code,(data if raw else json.loads(data or b'{}'))

    def test_api_needs_the_session_token(self):
        for path in ('/api/state','/api/catalog','/api/art?path='+urllib.parse.quote(str(self.cover))):
            self.assertEqual(self.call(path,token=False)[0],401,path)
        self.assertEqual(self.call('/api/state',body={},token=False)[0],401)
        status,_=self.call('/api/health?token=wrong',token=False);self.assertEqual(status,401)

    def test_read_routes_answer(self):
        status,health=self.call('/api/health');self.assertEqual(status,200);self.assertTrue(health['demo'])
        status,state=self.call('/api/state');self.assertEqual(status,200);self.assertTrue(state['library'] if 'library' in state else state)
        for path in ('/api/ecosystem','/api/jobs','/api/hidden','/api/catalog','/api/catalog?q=zelda','/api/catalog?platform=Switch%202'):
            status,value=self.call(path);self.assertEqual(status,200,path);self.assertIsInstance(value,(dict,list),path)
        status,catalog=self.call('/api/catalog')
        rows=catalog.get('items') or catalog.get('catalog') or catalog.get('ports') or (catalog if isinstance(catalog,list) else [])
        self.assertTrue(rows,'the catalog has entries')
        repo=next(r.get('repository') for r in rows if r.get('repository'))
        status,_=self.call('/api/port/detail?repo='+urllib.parse.quote(repo));self.assertEqual(status,200)
        self.assertEqual(self.call('/api/port/detail?repo=nobody%2Fnothing')[0],404)
        self.assertEqual(self.call('/api/nope')[0],404)

    def test_covers_are_served_but_other_files_never(self):
        status,data=self.call('/api/art?path='+urllib.parse.quote(str(self.cover)),raw=True);self.assertEqual((status,data[:4]),(200,b'\x89PNG'))
        for target in (self.secret,self.home/'.ssh/id_rsa',pathlib.Path('/etc/passwd')):
            status,data=self.call('/api/art?path='+urllib.parse.quote(str(target)),raw=True);self.assertEqual(status,404,target);self.assertNotIn(b'secret',data)

    def test_static_files_stay_inside_the_ui_folder(self):
        for path in ('/','/../ui-private/secret.txt','/%2e%2e/ui-private/secret.txt','/..%2fui-private%2fsecret.txt'):
            status,data=self.call(path,token=False,raw=True)
            self.assertNotEqual(data.strip(),b'no',path);self.assertIn(status,(200,404),path)

    def test_demo_game_actions_and_settings(self):
        status,state=self.call('/api/state');games=state.get('library') or state.get('games') or []
        self.assertTrue(games);game=games[0]['id']
        status,value=self.call(f'/api/game/{game}/favorite',{});self.assertEqual(status,200);self.assertIsInstance(value.get('favorite'),bool)
        status,value=self.call(f'/api/game/{game}/profile',{'profile':'quality'});self.assertEqual((status,value.get('profile')),(200,'quality'))
        status,value=self.call(f'/api/game/{game}/steam',{});self.assertEqual(status,200)
        self.assertEqual(self.call('/api/game/does-not-exist/favorite',{})[0],404)
        status,prefs=self.call('/api/settings',{'sounds':False,'language':'en'});self.assertEqual(status,200)
        self.assertEqual(self.call('/api/state')[1].get('prefs',{}).get('sounds',False),False)
        status,sync=self.call('/api/sync/prefs',{'conflict_policy':'skip'});self.assertEqual(status,200)


class ProgressTextTests(unittest.TestCase):
    def test_build_output_becomes_a_step_a_person_can_read(self):
        from deck_library.ui_bridge import _step_text
        shown='Compilando OpenPete desde el disco (menos de un minuto)'
        self.assertEqual(_step_text('Extrayendo','x'),'Extrayendo')
        self.assertEqual(_step_text('[first-boot]   20/79',shown),shown+': 25 %')
        self.assertEqual(_step_text('[ 45%] Building C object',shown+': 25 %'),shown+': 45 %')
        self.assertEqual(_step_text(' 31.82 [info ] loop: frame=129 prims=1211',shown+': 25 %'),shown+': 25 %')
        self.assertEqual(_step_text('-- Configuring done','Descargando a.zip: 1 de 2 MB'),'Preparando el juego…')

    def test_phone_only_ports_are_left_out(self):
        from deck_library.port_setup import runs_here
        self.assertFalse(runs_here({'supported_os':['android']}));self.assertTrue(runs_here({'supported_os':['Windows','android']}));self.assertTrue(runs_here({}))

if __name__=='__main__':unittest.main()
