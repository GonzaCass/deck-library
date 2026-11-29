"""GitHub stars and dates of port repositories, cached for a day to stay under the anonymous API limit."""
import json,time
from . import ports,updates

CACHE='repo-info.json'
TTL=24*3600


def _load(store):
    try:value=json.loads((store.root/CACHE).read_text())
    except (OSError,ValueError):return {}
    return value if isinstance(value,dict) else {}


def _save(store,cache):
    path=store.root/CACHE;temporary=path.with_name(path.name+'.new')
    temporary.write_text(json.dumps(cache,sort_keys=True));temporary.replace(path)


def summarize(document):
    """Only the fields the variant picker shows."""
    def day(value):return str(value or '')[:10]
    return {'name':str(document.get('full_name') or ''),'stars':int(document.get('stargazers_count') or 0),'created':day(document.get('created_at')),'updated':day(document.get('pushed_at') or document.get('updated_at')),'archived':bool(document.get('archived'))}


def get(store,repositories,fetch=updates.fetch_json,now=time.time):
    """{repository (lower case): summary}. Repositories that cannot be read are left out; stale entries are kept on failure."""
    cache=_load(store);result={};changed=False;moment=now()
    for repository in repositories:
        key=repository.casefold()
        if not ports.valid_repository(repository) or key.startswith('web/'):continue
        cached=cache.get(key)
        if isinstance(cached,dict) and moment-cached.get('time',0)<TTL:result[key]=cached['info'];continue
        try:info=summarize(fetch('https://api.github.com/repos/'+repository))
        except Exception:
            if isinstance(cached,dict):result[key]=cached['info']
            continue
        cache[key]={'time':moment,'info':info};result[key]=info;changed=True
    if changed:
        try:_save(store,cache)
        except OSError:pass
    return result


def distinct(items,info):
    """GitHub redirects renamed or transferred repositories: keep one item per real repository, preferring its current name."""
    groups={}
    for item in items:
        key=item['repository'].casefold();real=((info.get(key) or {}).get('name') or key).casefold()
        groups.setdefault(real,[]).append(item)
    return [next((i for i in group if i['repository'].casefold()==real),group[0]) for real,group in groups.items()]


def order(items,info):
    """Most GitHub stars first; equal or unknown counts keep the most recently updated first."""
    def key(item):
        data=info.get(item['repository'].casefold()) or {}
        return (-data.get('stars',-1),-int((data.get('updated') or '0000-00-00').replace('-','')),item['repository'].casefold())
    return sorted(items,key=key)
