"""WSGI JSON service. SQLite, validated presets and device authentication."""
import contextlib,hashlib,ipaddress,json,os,pathlib,re,secrets,sqlite3,sys,time,urllib.parse,urllib.request
from deck_library.presets import validate
from .oidc import DeviceAuth
LIMIT=128*1024

def digest(value):return hashlib.sha256(value.encode()).hexdigest()

def client_address(environ,trusted_proxies=()):
    remote=environ.get('REMOTE_ADDR','unknown')
    try:
        address=ipaddress.ip_address(remote)
        if any(address in network for network in trusted_proxies):
            return str(ipaddress.ip_address(environ.get('HTTP_X_REAL_IP','')))
    except ValueError:pass
    return remote

def github(url,data=None,token=None):
    headers={'Accept':'application/json','User-Agent':'DeckLibrary-Community'}
    if token:headers['Authorization']='Bearer '+token
    request=urllib.request.Request(url,data=urllib.parse.urlencode(data).encode() if data is not None else None,headers=headers)
    with urllib.request.urlopen(request,timeout=15) as response:raw=response.read(1024*1024+1)
    if len(raw)>1024*1024:raise ValueError('Respuesta de GitHub demasiado grande.')
    return json.loads(raw)

REQUEST_STATES=('new','investigating','fixed','declined')

class API:
    def __init__(self,path=None,client_id=None,oidc_issuer=None,oidc_client=None,review_required=None):
        self.path=str(path or os.environ.get('COMMUNITY_DB','/data/community.sqlite3'));self.client_id=client_id or os.environ.get('GITHUB_CLIENT_ID','')
        issuer=oidc_issuer or os.environ.get('OIDC_ISSUER','');client=oidc_client or os.environ.get('OIDC_CLIENT_ID','')
        self.oidc=DeviceAuth(issuer,client) if issuer and client else None
        self.review_required=(os.environ.get('COMMUNITY_REVIEW_REQUIRED','false').lower()=='true') if review_required is None else review_required
        self.admins={login.strip().lower() for login in os.environ.get('COMMUNITY_ADMINS','').split(',') if login.strip()}
        self.notify_url=os.environ.get('COMMUNITY_NOTIFY_URL','')
        self.trusted_proxies=tuple(ipaddress.ip_network(value.strip()) for value in os.environ.get('COMMUNITY_TRUST_PROXY_CIDRS','').split(',') if value.strip())
        pathlib.Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.executescript('''PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, uid TEXT NOT NULL, login TEXT NOT NULL, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS devices(hash TEXT PRIMARY KEY, code TEXT NOT NULL, expires REAL NOT NULL, next_poll REAL NOT NULL, interval INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS presets(id TEXT PRIMARY KEY, uid TEXT NOT NULL, login TEXT NOT NULL, game TEXT NOT NULL, adapter TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS feedback(preset TEXT NOT NULL, uid TEXT NOT NULL, result TEXT NOT NULL, notes TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY(preset,uid));
            CREATE TABLE IF NOT EXISTS rates(key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires REAL NOT NULL);''')
            db.execute('CREATE TABLE IF NOT EXISTS bug_reports(id TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL)')
            db.execute("CREATE TABLE IF NOT EXISTS game_requests(id TEXT PRIMARY KEY, login TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, platform TEXT NOT NULL, details TEXT NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL)")
            db.execute('BEGIN IMMEDIATE')
            for table,column,definition in [('devices','provider',"TEXT NOT NULL DEFAULT 'github'"),('feedback','rating','INTEGER'),('feedback','author',"TEXT NOT NULL DEFAULT ''"),('game_requests','uid',"TEXT NOT NULL DEFAULT ''"),('game_requests','category',"TEXT NOT NULL DEFAULT 'emulated'"),('game_requests','repository',"TEXT NOT NULL DEFAULT ''"),('game_requests','seen','REAL NOT NULL DEFAULT 0'),('game_requests','report_id',"TEXT NOT NULL DEFAULT ''")]:
                if column not in {r['name'] for r in db.execute('PRAGMA table_info('+table+')')}:db.execute('ALTER TABLE '+table+' ADD COLUMN '+column+' '+definition)
            db.execute('CREATE TABLE IF NOT EXISTS request_replies(id INTEGER PRIMARY KEY AUTOINCREMENT, request TEXT NOT NULL, note TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS request_replies_request ON request_replies(request,id)')
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS request_report ON game_requests(report_id) WHERE report_id!=''")
            from .requests import backfill_reports
            backfill_reports(db)
    @contextlib.contextmanager
    def db(self):
        with contextlib.closing(sqlite3.connect(self.path,timeout=10)) as connection:
            connection.row_factory=sqlite3.Row
            with connection:yield connection
    def session(self,token):
        with self.db() as db:row=db.execute('SELECT uid,login FROM tokens WHERE hash=? AND expires>?',(digest(token),time.time())).fetchone()
        if row is None:raise PermissionError('Iniciá sesión para publicar o comentar.')
        return dict(row)
    def rate(self,key,limit=30,seconds=60):
        now=time.time()
        with self.db() as db:
            db.execute('DELETE FROM rates WHERE expires<?',(now,));db.execute('INSERT INTO rates VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1',(key,now+seconds));row=db.execute('SELECT count FROM rates WHERE key=?',(key,)).fetchone()
            if row['count']>limit:raise ValueError('Demasiadas solicitudes. Esperá antes de repetir.')
    def is_admin(self,token):
        """True for a signed-in account whose login is listed in COMMUNITY_ADMINS. Anyone else, or a bad token, is simply not an administrator."""
        try:user=self.session(token)
        except PermissionError:return False
        return self.admin_user(user)
    def admin_user(self,user):
        """Administrators are Keycloak accounts only: a GitHub login with the same name must never match. An entry is a username or `sub:<Keycloak subject id>`."""
        if not user['uid'].startswith('oidc:'):return False
        return user['login'].lower() in self.admins or 'sub:'+user['uid'].rsplit(':',1)[-1].lower() in self.admins
    def notify(self,identifier,title,platform):
        """Tell the owner a request arrived. Only the number, the game and the platform leave the server; never the author or the details."""
        if not self.notify_url.startswith('https://'):return
        text=f'Nueva solicitud {identifier}: {title} ({platform})'
        discord='discord.com/api/webhooks' in self.notify_url or 'discordapp.com/api/webhooks' in self.notify_url
        data=json.dumps({'content':text,'allowed_mentions':{'parse':[]}}).encode() if discord else text.encode()
        request=urllib.request.Request(self.notify_url,data=data,headers={'Content-Type':'application/json' if discord else 'text/plain; charset=utf-8','User-Agent':'DeckLibrary-Community'})
        try:urllib.request.urlopen(request,timeout=4).close()
        except Exception:pass  # a notification failure must never lose or reject the request
    def seed_profiles(self,game,adapter,remote='local'):
        from deck_library import presets
        from deck_library.models import Store,Entry
        platforms={'eden':'Switch','wiicompiled':'WiiCompiled','prism':'Minecraft','dolphin':'Wii','duckstation':'PlayStation','project2099':'Windows','narutorise':'Windows'}
        if adapter not in platforms or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',game):return
        with self.db() as db:
            known=db.execute("SELECT 1 FROM presets WHERE game=? AND adapter=? AND uid='builtin'",(game.lower(),adapter)).fetchone()
        if not known:self.rate('seed:'+remote,30,3600)
        entry=Entry(game,['unused'],platform=platforms[adapter],game_id=game,metadata={'adapter':adapter})
        if presets.public_game_id(entry).lower()!=game.lower():return
        catalog_store=Store(pathlib.Path(self.path).parent/'catalog')
        values=presets.recommended(entry,catalog_store)
        with self.db() as db:
            for value in values:
                identifier=digest('builtin:'+value['id'])[:32]
                db.execute("INSERT INTO presets VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,login=excluded.login WHERE presets.uid='builtin' AND presets.body!=excluded.body",(identifier,'builtin',value['author'],game.lower(),adapter,json.dumps(value,ensure_ascii=False),'approved',time.time()))
    def handle(self,method,path,query,body,token='',remote='local'):
        now=time.time()
        if method=='GET' and path=='/health':
            from deck_library import __version__
            from deck_library.presets import REGISTRY
            return {'ok':True,'schema_version':1,'version':__version__,'profile_adapters':list(REGISTRY),'profile_instructions':True,'login_available':bool(self.client_id or self.oidc),'review_required':self.review_required,'bug_reports':True,'request_delete':True,'game_requests':True,'request_replies':True,'report_tracking':True}
        if method=='POST' and path=='/v1/bug-reports':
            from deck_library.bug_report import validate_report,sanitize
            self.rate('report:'+remote,5,3600);report=validate_report(sanitize(body))
            identifier=secrets.token_hex(8)
            user=self.session(token) if token else None
            from .requests import link_report
            with self.db() as db:
                db.execute('INSERT INTO bug_reports VALUES(?,?,?)',(identifier,json.dumps(report,ensure_ascii=False),now))
                request_id=link_report(db,identifier,report,now,user)
            self.notify(request_id,report['title'],'Deck Library')
            return {'id':identifier,'request_id':request_id,'received':True}
        if method=='POST' and path=='/v1/requests':
            from .requests import create
            return create(self,body,token,remote)
        if method=='GET' and path=='/v1/me/requests':
            from .requests import mine
            return mine(self,token)
        match=re.fullmatch(r'/v1/me/requests/([0-9a-f]{8})/read',path)
        if method=='POST' and match:
            from .requests import read
            return read(self,match[1],body,token)
        if path.startswith('/v1/admin/'):
            # Not an administrator: the route does not exist.
            if not self.is_admin(token):raise FileNotFoundError('Ruta no disponible.')
            if method=='GET' and path=='/v1/admin/requests':
                state=query.get('state',[''])[0]
                with self.db() as db:rows=db.execute("SELECT * FROM game_requests WHERE (?='' OR state=?) ORDER BY created DESC LIMIT 200",(state,state)).fetchall()
                return {'requests':[dict(r) for r in rows]}
            diagnostic_match=re.fullmatch(r'/v1/admin/requests/([0-9a-f]{8})/diagnostic',path)
            if method=='GET' and diagnostic_match:
                from .requests import diagnostic
                return diagnostic(self,diagnostic_match[1])
            delete_match=re.fullmatch(r'/v1/admin/requests/([0-9a-f]{8})/delete',path)
            if method=='POST' and delete_match:
                from .requests import delete
                return delete(self,delete_match[1],body)
            match=re.fullmatch(r'/v1/admin/requests/([0-9a-f]{8})',path)
            if method=='POST' and match:
                from .requests import reply
                return reply(self,match[1],body)
        if method=='GET' and path=='/v1/auth/providers':return {'providers':([{'id':'keycloak','name':'Cuenta propia'}] if self.oidc else [])+([{'id':'github','name':'GitHub'}] if self.client_id else [])}
        if path.startswith('/v1/auth/'):
            self.rate('auth:'+remote,40)
            if method=='POST' and path=='/v1/auth/start' and body.get('provider')=='keycloak':
                if not self.oidc:raise ValueError('El acceso con cuenta propia todavía no está configurado.')
                value=self.oidc.start();secret=secrets.token_urlsafe(32);interval=max(5,int(value.get('interval',5)))
                with self.db() as db:db.execute('INSERT INTO devices(hash,code,expires,next_poll,interval,provider) VALUES(?,?,?,?,?,?)',(digest(secret),value['device_code'],now+min(int(value['expires_in']),900),now+interval,interval,'keycloak'))
                return {**{key:value[key] for key in ('user_code','verification_uri','verification_uri_complete') if key in value},'wait_key':secret,'interval':interval}
            if method=='POST' and path=='/v1/auth/poll':
                with self.db() as db:device=db.execute('SELECT * FROM devices WHERE hash=? AND expires>?',(digest(body.get('wait_key','')),now)).fetchone()
                if device and device['provider']=='keycloak':
                    if now<device['next_poll']:return {'state':'pending','interval':device['interval']}
                    with self.db() as db:db.execute('UPDATE devices SET next_poll=? WHERE hash=?',(now+device['interval'],device['hash']))
                    value=self.oidc.poll(device['code'])
                    if value.get('error') in ('authorization_pending','slow_down'):
                        interval=device['interval']+(5 if value['error']=='slow_down' else 0)
                        with self.db() as db:db.execute('UPDATE devices SET interval=?,next_poll=? WHERE hash=?',(interval,now+interval,device['hash']))
                        return {'state':'pending','interval':interval}
                    if not value.get('access_token'):raise ValueError('La autorización se rechazó o venció. Volvé a iniciar sesión.')
                    sub,login=self.oidc.user(value['access_token']);uid='oidc:'+digest(self.oidc.issuer)[:16]+':'+sub;session=secrets.token_urlsafe(40)
                    with self.db() as db:
                        db.execute('DELETE FROM devices WHERE hash=?',(device['hash'],));db.execute('INSERT INTO tokens VALUES(?,?,?,?)',(digest(session),uid,login,now+30*86400))
                    return {'state':'connected','token':session,'login':login}
            if method=='POST' and path=='/v1/auth/start':
                if not self.client_id:raise ValueError('El servidor todavía no tiene configurado el acceso con GitHub.')
                value=github('https://github.com/login/device/code',{'client_id':self.client_id,'scope':''})
                if not value.get('device_code'):raise ValueError('GitHub no pudo iniciar la autenticación.')
                secret=secrets.token_urlsafe(32);interval=max(5,int(value['interval']))
                with self.db() as db:
                    db.execute('DELETE FROM devices WHERE expires<?',(now,));db.execute('INSERT INTO devices(hash,code,expires,next_poll,interval) VALUES(?,?,?,?,?)',(digest(secret),value['device_code'],now+min(int(value['expires_in']),900),now+interval,interval))
                return {'wait_key':secret,'user_code':value['user_code'],'verification_uri':'https://github.com/login/device','interval':interval}
            if method=='POST' and path=='/v1/auth/poll':
                key=digest(body.get('wait_key',''))
                with self.db() as db:
                    row=db.execute('SELECT * FROM devices WHERE hash=? AND expires>?',(key,now)).fetchone()
                    if row is None:raise ValueError('El código venció. Iniciá sesión otra vez.')
                    if now<row['next_poll']:return {'state':'pending','interval':row['interval']}
                    db.execute('UPDATE devices SET next_poll=? WHERE hash=?',(now+row['interval'],key))
                value=github('https://github.com/login/oauth/access_token',{'client_id':self.client_id,'device_code':row['code'],'grant_type':'urn:ietf:params:oauth:grant-type:device_code'})
                if value.get('error') in ('authorization_pending','slow_down'):
                    interval=row['interval']+(5 if value['error']=='slow_down' else 0)
                    with self.db() as db:db.execute('UPDATE devices SET interval=?,next_poll=? WHERE hash=?',(interval,now+interval,key))
                    return {'state':'pending','interval':interval}
                if not value.get('access_token'):raise ValueError('GitHub rechazó o venció la autorización.')
                user=github('https://api.github.com/user',token=value['access_token']);uid=str(user['id']);login=user['login'];session=secrets.token_urlsafe(40)
                with self.db() as db:
                    db.execute('DELETE FROM tokens WHERE expires<?',(now,));db.execute('DELETE FROM devices WHERE hash=?',(key,));db.execute('INSERT INTO tokens VALUES(?,?,?,?)',(digest(session),uid,login,now+30*86400))
                return {'state':'connected','token':session,'login':login}
        if method=='GET' and path=='/v1/me':
            user=self.session(token);return {'login':user['login'],'admin':self.admin_user(user)}
        if method=='POST' and path=='/v1/logout':
            with self.db() as db:db.execute('DELETE FROM tokens WHERE hash=?',(digest(token),))
            return {'ok':True}
        if method=='GET' and path=='/v1/me/presets':
            user=self.session(token);game=query.get('game',[''])[0];adapter=query.get('adapter',[''])[0]
            with self.db() as db:rows=db.execute("SELECT id,login,body,updated,status FROM presets WHERE uid=? AND (?='' OR game=?) AND (?='' OR adapter=?) ORDER BY updated DESC LIMIT 25",(user['uid'],game,game,adapter,adapter)).fetchall()
            return {'presets':[{'id':r['id'],'author':r['login'],'preset':json.loads(r['body']),'updated':r['updated'],'status':r['status']} for r in rows]}
        if method=='GET' and path=='/v1/presets':
            game=query.get('game',[''])[0];adapter=query.get('adapter',[''])[0]
            self.seed_profiles(game,adapter,remote)
            with self.db() as db:rows=db.execute("SELECT id,login,body,updated,(SELECT COUNT(*) FROM feedback f WHERE f.preset=presets.id AND result='works') AS works,(SELECT COUNT(*) FROM feedback f WHERE f.preset=presets.id AND result='issues') AS issues FROM presets WHERE status='approved' AND (?='' OR game=?) AND (?='' OR adapter=?) ORDER BY updated DESC LIMIT 25",(game,game,adapter,adapter)).fetchall()
            values=[]
            with self.db() as db:
                for r in rows:
                    stats=db.execute('SELECT AVG(rating) AS average,COUNT(rating) AS count FROM feedback WHERE preset=?',(r['id'],)).fetchone()
                    values.append({'id':r['id'],'author':r['login'],'preset':json.loads(r['body']),'updated':r['updated'],'works':r['works'],'issues':r['issues'],'rating':stats['average'],'ratings':stats['count']})
            return {'presets':values}
        if method=='POST' and path=='/v1/presets':
            user=self.session(token);self.rate('post:'+user['uid'],10,3600);value=validate(body)
            if value['license']!='MIT':raise ValueError('La publicación comunitaria requiere licencia MIT.')
            value={**value,'author':user['login']};identifier=digest(user['uid']+':'+value['id'])[:32]
            status='pending' if self.review_required else 'approved'
            with self.db() as db:
                db.execute("INSERT INTO presets VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,game=excluded.game,adapter=excluded.adapter,status=excluded.status,updated=excluded.updated",(identifier,user['uid'],user['login'],value['game']['id'].lower(),value['adapter']['id'],json.dumps(value,ensure_ascii=False),status,now))
            return {'id':identifier,'status':status}
        match=re.fullmatch(r'/v1/presets/([a-f0-9]{32})/feedback',path)
        if method=='GET' and match:
            with self.db() as db:
                if not db.execute("SELECT 1 FROM presets WHERE id=? AND status='approved'",(match[1],)).fetchone():raise FileNotFoundError('Perfil no disponible.')
                rows=db.execute("SELECT author,rating,result,notes,updated FROM feedback WHERE preset=? ORDER BY updated DESC LIMIT 50",(match[1],)).fetchall()
            return {'comments':[dict(row) for row in rows]}
        if method=='POST' and match:
            user=self.session(token);self.rate('feedback:'+user['uid'],30,3600)
            rating=body.get('rating');result=body.get('result') or ('works' if rating is not None and type(rating) is int and rating>=3 else 'issues');notes=body.get('notes','')
            if rating is not None and (type(rating) is not int or not 1<=rating<=5):raise ValueError('La valoración debe estar entre 1 y 5.')
            if result not in ('works','issues') or not isinstance(notes,str) or len(notes)>2000:raise ValueError('Comentario inválido.')
            with self.db() as db:
                owner=db.execute("SELECT uid FROM presets WHERE id=? AND status='approved'",(match[1],)).fetchone()
                if not owner:raise ValueError('Perfil no disponible.')
                if owner['uid']==user['uid']:raise ValueError('No se puede valorar el propio perfil.')
                db.execute('INSERT INTO feedback(preset,uid,result,notes,updated,rating,author) VALUES(?,?,?,?,?,?,?) ON CONFLICT(preset,uid) DO UPDATE SET result=excluded.result,notes=excluded.notes,updated=excluded.updated,rating=excluded.rating,author=excluded.author',(match[1],user['uid'],result,notes,now,rating,user['login']))
            return {'ok':True}
        raise FileNotFoundError('Ruta no disponible.')
    def __call__(self,environ,start_response):
        try:
            method=environ.get('REQUEST_METHOD','GET');size=int(environ.get('CONTENT_LENGTH') or 0)
            if not 0<=size<=LIMIT:raise ValueError('El documento supera 128 KiB.')
            if method in ('POST','PUT') and not environ.get('CONTENT_TYPE','').startswith('application/json'):raise ValueError('Se requiere JSON.')
            raw=environ['wsgi.input'].read(size) if size else b'{}';body=json.loads(raw)
            if not isinstance(body,dict):raise ValueError('Se requiere un objeto JSON.')
            value=self.handle(method,environ.get('PATH_INFO','/'),urllib.parse.parse_qs(environ.get('QUERY_STRING','')),body,environ.get('HTTP_AUTHORIZATION','').removeprefix('Bearer '),client_address(environ,self.trusted_proxies));status='200 OK'
        except PermissionError as error:status='401 Unauthorized';value={'error':str(error)}
        except FileNotFoundError as error:status='404 Not Found';value={'error':str(error)}
        except (ValueError,TypeError,KeyError) as error:status='400 Bad Request';value={'error':str(error)}
        except Exception:status='503 Service Unavailable';value={'error':'El servicio no pudo completar la solicitud.'}
        data=json.dumps(value,ensure_ascii=False).encode();start_response(status,[('Content-Type','application/json; charset=utf-8'),('Content-Length',str(len(data))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')]);return [data]

def application(environ,start_response):
    global _api
    if _api is None:_api=API()
    return _api(environ,start_response)
_api=None

def accounts(db,now=None):
    """Accounts with a live session: login, provider and the stable COMMUNITY_ADMINS entry for Keycloak ones."""
    rows=db.execute('SELECT uid,login,MAX(expires) AS expires FROM tokens WHERE expires>? GROUP BY uid ORDER BY login',(now or time.time(),)).fetchall()
    return [{'login':r['login'],'provider':'keycloak' if r['uid'].startswith('oidc:') else 'github','entry':'sub:'+r['uid'].rsplit(':',1)[-1] if r['uid'].startswith('oidc:') else ''} for r in rows]

def pinned_admins(value,db,now=None):
    """COMMUNITY_ADMINS with each username replaced by the subject id of the one Keycloak account that uses it.
    A name with no signed-in Keycloak account, or with more than one, is kept and reported."""
    known=accounts(db,now);result=[];unresolved=[]
    for item in (v.strip() for v in value.split(',')):
        if not item:continue
        if item.lower().startswith('sub:'):result.append(item);continue
        matches={a['entry'] for a in known if a['provider']=='keycloak' and a['login'].lower()==item.lower()}
        if len(matches)==1:result.append(matches.pop())
        else:result.append(item);unresolved.append(item)
    return ','.join(dict.fromkeys(result)),unresolved

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['pending','approve','reject','backup','requests','request','delete-request','accounts','admin-ids']);parser.add_argument('id',nargs='?');parser.add_argument('--state',default='');parser.add_argument('--note',default='');args=parser.parse_args();api=API()
    with api.db() as db:
        if args.action=='accounts':
            for a in accounts(db):print(f"{a['login']:<24} {a['provider']:<9} {a['entry'] or '(no puede ser administradora)'}")
        elif args.action=='admin-ids':
            value,unresolved=pinned_admins(os.environ.get('COMMUNITY_ADMINS',''),db)
            for name in unresolved:print(f'Sin resolver: {name} (iniciar sesión en la app con esa cuenta de Keycloak y repetir).',file=sys.stderr)
            print('COMMUNITY_ADMINS='+value)
        elif args.action=='pending':print(json.dumps([dict(r) for r in db.execute("SELECT id,login,body FROM presets WHERE status='pending'")],ensure_ascii=False,indent=2))
        elif args.action=='requests':
            for r in db.execute("SELECT id,state,title,platform,login,created FROM game_requests WHERE (?='' OR state=?) ORDER BY created DESC",(args.state,args.state)):print(f"{r['id']}  {r['state']:<13} {time.strftime('%Y-%m-%d',time.localtime(r['created']))}  {r['title']} ({r['platform']})"+(f"  por {r['login']}" if r['login'] else ''))
        elif args.action=='request':
            if not args.id:parser.error('Falta el ID.')
            if args.state:
                if args.state not in REQUEST_STATES:parser.error('Estado: '+', '.join(REQUEST_STATES))
                if not db.execute('UPDATE game_requests SET state=?,note=?,updated=? WHERE id=?',(args.state,args.note[:500],time.time(),args.id)).rowcount:raise SystemExit('No se encontró la solicitud.')
            row=db.execute('SELECT * FROM game_requests WHERE id=?',(args.id,)).fetchone()
            if row is None:raise SystemExit('No se encontró la solicitud.')
            print(json.dumps(dict(row),ensure_ascii=False,indent=2))
        elif args.action=='delete-request':
            if not args.id:parser.error('Falta el ID.')
            from .requests import delete
            try:delete(api,args.id,{'confirm':args.id})
            except FileNotFoundError as error:raise SystemExit(str(error))
            print('Solicitud '+args.id+' borrada.')
        elif args.action=='backup':
            if not args.id:parser.error('Falta el archivo de destino.')
            with contextlib.closing(sqlite3.connect(args.id)) as target:db.backup(target)
        else:
            if not args.id:parser.error('Falta el ID.')
            changed=db.execute('UPDATE presets SET status=? WHERE id=?',('approved' if args.action=='approve' else 'rejected',args.id)).rowcount
            if not changed:raise SystemExit('No se encontró el perfil.')
            print(args.action+': '+args.id)
