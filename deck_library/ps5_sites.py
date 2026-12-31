"""The web pages that payloads and homebrew apps serve from a PS5: which ones answer now, and how each one is called."""
import html
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor

from . import ports

# These run or inspect whatever they receive, so nothing is ever sent to them.
LOADERS = {744, 1337, 2121, 2323, 3232, 9020, 9021, 9022, 9023, 9025, 9026, 9027, 9040, 9090, 9092, 9998, 12800, 50000}
USUAL = [port for port in (80, 1234, 3000, 3001, 4000, 5000, 5001, 6060, 6969, 7000, 7070, 7777, *range(8000, 8101), 8123, 8181, 8191, 8222, 8282, 8383, 8484,
                           8585, 8686, 8787, 8800, *range(8880, 8891), 8899, 8989, 8999, 9000, 9001, 9080, 9191, 9999, 10000, 10101, 12345) if port not in LOADERS]
EVERY = [port for port in range(1024, 20000) if port not in LOADERS]
MAX_SITES = 30


def _name(page, port):
    """The title of the page, without the version and build notes after it."""
    found = re.search(r'<title[^>]*>(.*?)</title>', page, re.S | re.I)
    text = ' '.join(re.sub(r'[\0-\x1f]', ' ', html.unescape(found[1])).split()) if found else ''
    return re.split(r'\s+(?:v?\d+\.\d|\()', text)[0].strip(' -|·')[:60] or f'Sitio {port}'


def probe(host, port, wait=1.0):
    """{'port', 'name'} when a page answers there, or None."""
    try:
        with socket.create_connection((host, port), wait) as link:
            link.settimeout(wait * 2)
            link.sendall(f'GET / HTTP/1.1\r\nHost: {host}:{port}\r\nAccept: text/html\r\nConnection: close\r\n\r\n'.encode())
            data, limit = b'', time.monotonic() + 3
            while len(data) < 65536 and b'</title>' not in data.lower() and time.monotonic() < limit:
                block = link.recv(16384)
                if not block:
                    break
                data += block
    except OSError:
        return None
    head, _, body = data.partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    status = re.match(r'HTTP/1\.[01] (\d{3})', lines[0])
    if not status or not (status[1] in ('401', '403') or status[1][0] in '23'):
        return None
    kind = next((line.lower() for line in lines[1:] if line.lower().startswith('content-type:')), '')
    page = body.decode('utf-8', 'replace')
    if status[1][0] != '3' and 'html' not in kind and '<html' not in page[:2000].lower():
        return None  # a service for programs, not a page
    return {'port': port, 'name': _name(page, port)}


def look(host, candidates, progress=lambda text: None, cancel=None):
    """The pages that answer now, in order of port."""
    candidates, found, done = list(dict.fromkeys(candidates)), [], 0

    def ask(port):
        ports.check_cancel(cancel)
        return probe(host, port, .8)
    with ThreadPoolExecutor(min(200, len(candidates) or 1)) as pool:
        for site in pool.map(ask, candidates):
            done += 1
            if site:
                found.append(site)
            if done % 500 == 0:
                progress(f'Buscando sitios en la PS5: {done * 100 // len(candidates)} %')
    return sorted(found, key=lambda site: site['port'])[:MAX_SITES]


def saved(value):
    """The remembered pages of the settings, whatever was written there."""
    result = {}
    for site in value if isinstance(value, list) else []:
        if isinstance(site, dict) and isinstance(site.get('port'), int) and 0 < site['port'] < 65536 and site['port'] not in LOADERS:
            result[site['port']] = {'port': site['port'], 'name': str(site.get('name') or f'Sitio {site["port"]}')[:60]}
    return [result[port] for port in sorted(result)][:MAX_SITES]


def remember(known, found):
    """The new pages join the known ones. One that does not answer today is kept for the next time."""
    return saved([*known, *found])
