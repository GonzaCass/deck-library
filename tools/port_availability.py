"""Write catalog/port-availability.json: the ports whose latest release has nothing Deck Library can install, and what to do instead.

Reads the live catalogue and the release metadata of every project; it downloads no game and runs nothing.
Usage: GITHUB_TOKEN=... python3 tools/port_availability.py [saved-catalog.json]"""
import json,os,pathlib,re,sys,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from deck_library import ports

HUB='https://github.com/'
def build(repo,where=''):return {'status':'build','url':HUB+repo+where}
# Read by a person in each project's own documentation on 2026-12-27. Everything else is classified from the published files.
READ={
 'nlwstein/skullburglar':{'status':'web','url':'https://skullburglar.stz.sh'},
 'cameronredmore/crash-team-racing-turbocharged':{'status':'moved','alt':'web/ctr-turbocharged'},
 'expansionpak/moderngekko':{'status':'moved','url':HUB+'ExpansionPak/Dreambound'},
 'opensmash-ultimate/ssbu-recomp':{'status':'moved','alt':'OpenSmash-Ultimate/OpenSmash-Ultimate'},
 'chasem-dev/sms-pc-port':{'status':'web','url':HUB+'chasem-dev/sms-launcher'},
 's95sedan/lifeline':build('S95Sedan/lifeline','#steam-deck'),
 'clearmoon247/kyujo-trilogy':build('clearmoon247/kyujo-trilogy','#readme'),
 'wnbdev/alter-echo-recomp':build('WNBDEV/alter-echo-recomp','#installing-on-linux'),
 'livmaster-dev/hommare-public':build('livmaster-dev/HommaRe-public','#building-from-source'),
 'thebradshaw/excite-truck-pc':build('thebradshaw/excite-truck-pc','#building'),
 'cblock85/goldeneye64recomp':build('cblock85/GoldenEye64Recomp','#readme'),
 'portingpete/black-2006-recomp':build('portingpete/Black-2006-Recomp','/blob/HEAD/docs/linux.md'),
 'yyozcan/tobiichi-port':build('YYOzcan/Tobiichi-Port','#readme'),
 'sm64pc/sm64ex':build('sm64pc/sm64ex','#readme'),
 'phoboslab/wipeout-rewrite':build('phoboslab/wipeout-rewrite','#readme'),
 'rexecproject/divax-native':build('ReXecProject/divax-native','#readme'),
 'bni/revolt':build('bni/revolt','#readme'),
 'doom2d/doom2d-rembo':build('Doom2D/doom2d-rembo','#readme'),
 'dougchansan/mk8-recomp':build('dougchansan/mk8-recomp','#native-runtime-in-development'),
 'yaz0r/azel':{'status':'windows-source'},'sp00nznet/flow':{'status':'windows-source'},'ymatrix1/portps5':{'status':'windows-source'},
 'pprism/terrariaogc':{'status':'windows-source'},'thenikito/littlebigplanet-3---pc':{'status':'windows-source'},
 'sp00nznet/tokyojungle':{'status':'unfinished'},'sp00nznet/twistedmetal':{'status':'unfinished'},
 'zeldaret/botw':{'status':'study'},'monsterdruide1/odysseydecomp':{'status':'study'},'ibtr54/driv3r-decompilation':{'status':'study'},'daviddaco1/nconr3decomp':{'status':'study'},
 'bigdaddyjrich/hctp-recomp':{'status':'paused'},'riseio/project-bumble':{'status':'retired'},
 'lolrd/gtav-nx':{'status':'systems','systems':['Switch']},'blacklineinteractive/driveclub-port':{'status':'none'},
 'zeldaret/tmc':{'status':'none','alt':'999sian/tmc'},
}
# Earlier releases that hold the game itself. The others only had drivers, sources or files for a phone.
EARLIER={'joseflores-dev/dot-hack-versus-port','dalerank/akhenaten','mrbaazzman/asphalt6-native','classicuo/classicuo','yodo113/daytona-reborn-beta','novapowers0/db-final-bout-recomp','juzzlin/dustracing2d','funkincrew/funkin','moesuito/gt4-staticrecomp','cefege/harry-potter-2-chamber-of-secrets-pc','glkarin/com.n0n3m4.diii4a','webmonkey44/jazzjackrabbit-rs-project','nevat/abbayedesmorts-gpl','smcgames/paper-mario-recut','jaenster/redivivus'}
IGNORED=re.compile(r'sha256|sha512|md5|checksum|sums|\.(json|txt|asc|sig|md|png|jpg|pdf|minisig|yml)$|sources?\b|src|symbols|notices',re.I)

def query(text):
    call=urllib.request.Request('https://api.github.com/graphql',json.dumps({'query':text}).encode(),{'Content-Type':'application/json'})
    call.add_unredirected_header('Authorization','Bearer '+os.environ['GITHUB_TOKEN'])
    return json.load(urllib.request.urlopen(call,timeout=40))['data']

FIELDS='nameWithOwner latestRelease{tagName releaseAssets(first:80){nodes{name}}} releases(first:12,orderBy:{field:CREATED_AT,direction:DESC}){nodes{tagName isDraft releaseAssets(first:80){nodes{name}}}}'
def releases(batch):
    """(item, repository or None when it is gone). A failed batch is split; one repository that keeps failing stops the run."""
    text='query{'+' '.join('r%d:repository(owner:%s,name:%s){%s}'%(i,*map(json.dumps,a['repository'].split('/')),FIELDS) for i,a in enumerate(batch))+'}'
    for attempt in range(3):
        try:
            data=query(text)
            if data:return [(a,data.get('r%d'%i)) for i,a in enumerate(batch)]
        except (OSError,ValueError,KeyError):time.sleep(2)
    if len(batch)==1:raise SystemExit('No answer about '+batch[0]['repository'])
    half=len(batch)//2;return releases(batch[:half])+releases(batch[half:])

def system_of(name):
    """The system one published file is for, or '' when its name does not say."""
    low=name.lower();arm=re.search(r'arm64|aarch64|armv\d|armhf|(?<![a-z])arm(?![a-z])',low)
    for system,pattern in (('Android',r'\.(apk|aab|xapk)$|android'),('iPhone',r'\.ipa$|(?<![a-z])ios(?![a-z])'),('Mac',r'\.dmg$|\.pkg$|macos|osx|darwin|(?<![a-z])mac(?![a-z])'),('Switch',r'\.(nro|nsp)$')):
        if re.search(pattern,low):return system
    if low.endswith(('.exe','.msi')) or re.search(r'windows|(?<![a-z])win(32|64)?(?![a-z])',low):return 'Windows ARM' if arm else 'installer'
    return 'Linux ARM' if arm else ''

def classify(names,had_release):
    names=[n for n in names if not IGNORED.search(n)]
    if not names:return {'status':'source' if had_release else 'none'}
    systems=[system_of(n) for n in names]
    if '' in systems:return {'status':'files'}
    if 'installer' in systems:return {'status':'installer'}
    return {'status':'systems','systems':sorted(set(systems))}

def title(item):return re.sub(r'[^a-z0-9]','',re.sub(r'\(.*?\)','',(item.get('game_title') or item['name']).lower()))

def main():
    apps=json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')) if len(sys.argv)>1 else ports.fetch_catalog()
    from deck_library.port_setup import runs_here
    known={a['repository'].lower():a for a in apps}
    for raw in ports.BUILTIN:known.setdefault(raw['repository'].lower(),ports.clean(raw,raw.get('category','')))
    # A repository named with a dot in its owner is not on GitHub.
    asked=[a for a in known.values() if not a.get('web') and '.' not in a['repository'].split('/')[0]]
    with ThreadPoolExecutor(6) as pool:answers=[row for part in pool.map(releases,[asked[i:i+20] for i in range(0,len(asked),20)]) for row in part]
    found={};fine={}
    for raw in ports.BUILTIN:
        if raw.get('web'):fine.setdefault(title(known[raw['repository'].lower()]),[]).append((0,raw['repository']))
    for item,repo in answers:
        key=item['repository'].lower()
        if not repo:found[key]={'status':'gone'};continue
        rows=[r for r in repo['releases']['nodes'] if not r['isDraft']];latest=repo['latestRelease'] or (rows[0] if rows else None)
        assets=lambda release:[{'name':n['name'],'browser_download_url':''} for n in release['releaseAssets']['nodes']]
        plan=ports.package_plan(item,assets(latest)) if latest else None
        if plan:
            if runs_here(item) and key not in READ:fine.setdefault(title(item),[]).append((1 if plan['runtime']=='linux' else 2,item['repository']))
            continue
        earlier=next((r['tagName'] for r in rows if ports.package_plan(item,assets(r))),'') if key in EARLIER else ''
        value=dict(READ.get(key) or ({'status':'earlier','use':earlier} if earlier else classify([a['name'] for a in assets(latest)] if latest else [],bool(latest))))
        if latest:value['tag']=latest['tagName']
        found[key]=value
    for key,value in found.items():
        # The release the catalogue listed when this was checked: a newer one there means the project has moved on.
        value['seen_at']=int(known[key].get('release_at') or 0)
        if not value.get('alt') and value['status'] not in ('earlier','web'):
            other=sorted(fine.get(title(known[key]),[]))
            if other:value['alt']=other[0][1]
        if value.get('alt') and value['alt'].lower() not in known:raise SystemExit('Unknown alternative: '+value['alt'])
    result={'schema_version':1,'checked_at':time.strftime('%Y-%m-%d',time.gmtime()),'scope':'Release metadata and project documentation. No game was run.','ports':dict(sorted(found.items()))}
    (ROOT/'catalog/port-availability.json').write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n',encoding='utf-8',newline='\n')
    from collections import Counter
    print(len(answers),'checked',Counter(v['status'] for v in found.values()),'with an alternative:',sum('alt' in v for v in found.values()))

if __name__=='__main__':main()
