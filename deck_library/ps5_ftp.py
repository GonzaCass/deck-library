"""The FTP server a PS5 runs on the local network: find it, list folders and send files without ever replacing one."""
import ftplib
import io
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor

HOMEBREW = '/data/homebrew'
PORT = 2121
BLOCK = 1024 * 1024
# "drwxrwxrwx 2 1 0 65536 Dec 29 03:33 name". The server does not support MLSD.
LINE = re.compile(r'([a-z-])\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+([A-Z][a-z]{2}\s+\d+\s+\S+) (.+)', re.I)


class Entry:
    def __init__(self, name, folder, size, modified=''):
        self.name, self.folder, self.size, self.modified = name, folder, size, modified


def parse_line(line):
    match = LINE.fullmatch(line)
    if not match:
        return None
    kind, size, modified, name = match.groups()
    if kind == 'l':
        name = name.split(' -> ')[0]
    if name in ('.', '..') or re.search(r'[/\\\0]', name):
        return None
    return Entry(name, None if kind not in 'd-' else kind == 'd', int(size), modified)


def address(value):
    """(host, port) of a console on the local network."""
    host, _, port = str(value or '').strip().partition(':')
    try:
        ip = ipaddress.IPv4Address(host)
        number = int(port or PORT)
        if (ip.is_private or ip.is_loopback) and 0 < number < 65536:
            return host, number
    except ValueError:
        pass
    raise ValueError('Escribir la dirección de la PS5 en la red, por ejemplo 192.168.1.30.')


def checked(path):
    if not path.startswith('/') or re.search(r'[\r\n\0]', path) or '..' in path.split('/'):
        raise ValueError('La ruta de la PS5 no es válida.')
    return path


class Console:
    """One connection. `ftplib` always opens the data connection to the same address, whatever the reply says."""

    def __init__(self, target, timeout=10):
        self.ftp = ftplib.FTP(timeout=timeout, encoding='utf-8')
        try:
            self.ftp.connect(*target)
            self.ftp.login()
            self.ftp.voidcmd('TYPE I')
            self._as_stored()
        except (OSError, EOFError, ftplib.Error):
            self.ftp.close()
            raise ValueError('No se pudo conectar con la PS5. Revisar que esté encendida y con el servidor FTP activo.') from None

    def _as_stored(self):
        """Some servers decrypt executables while reading them, so what comes back is not what was sent. SELF switches that on and off."""
        try:
            if re.search(r'\benabled\b', self.ftp.sendcmd('SELF'), re.I):
                self.ftp.sendcmd('SELF')
        except ftplib.error_perm:
            pass  # a server without it sends files as they are

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.ftp.close()

    def list(self, folder):
        """What a folder holds. A folder that does not exist is empty."""
        lines = []
        try:
            self.ftp.retrlines('LIST ' + checked(folder), lines.append)
        except ftplib.error_perm as error:
            if not str(error).startswith('550'):
                raise
            return []
        return [entry for entry in map(parse_line, lines) if entry]

    def read(self, path, limit):
        data = io.BytesIO()

        def receive(block):
            data.write(block)
            if data.tell() > limit:
                raise ValueError('El archivo de la PS5 es más grande de lo esperado.')
        self.ftp.retrbinary('RETR ' + checked(path), receive, BLOCK)
        return data.getvalue()

    def each(self, path, receive):
        """Read a file of any size, block by block. `receive` may raise to stop."""
        self.ftp.retrbinary('RETR ' + checked(path), receive, BLOCK)

    def write(self, path, source, sent):
        """`sent` receives the size of each block and may raise to stop."""
        try:
            self.ftp.storbinary('STOR ' + checked(path), source, BLOCK, lambda block: sent(len(block)))
        except ftplib.Error:
            raise
        except OSError:
            # The console closes the data connection first and explains why on the other one.
            self.ftp.sock.settimeout(3)
            self.ftp.getresp()
            raise
        except Exception:
            # Stopped from here: let the console close the file, so that it does not come back after it is removed.
            try:
                self.ftp.sock.settimeout(3)
                self.ftp.getresp()
            except (OSError, EOFError, ftplib.Error):
                pass
            raise

    def make_folders(self, folder):
        current = '/data'
        for part in checked(folder).split('/')[2:]:
            current += '/' + part
            try:
                self.ftp.voidcmd('MKD ' + current)
            except ftplib.error_perm as error:
                if not str(error).startswith('550'):  # 550: it was already there
                    raise

    def rename(self, old, new):
        self.ftp.rename(checked(old), checked(new))

    def remove(self, path):
        self.ftp.voidcmd('DELE ' + checked(path))

    def remove_folder(self, folder):
        self.ftp.voidcmd('RMD ' + checked(folder))

    def free(self):
        """Free bytes, or None when this server cannot tell."""
        try:
            return int(self.ftp.sendcmd('AVBL /data').split()[1])
        except (ftplib.Error, ValueError, IndexError):
            return None


def _is_console(host):
    try:
        with socket.create_connection((host, PORT), 1.5):
            pass
        with Console((host, PORT), 5) as console:
            return bool(console.list(HOMEBREW))
    except (OSError, ValueError, EOFError, ftplib.Error):
        return False


def find():
    """Address of the PS5 on this network, or ''. Only a console with homebrew apps counts."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('192.168.255.254', 9))  # nothing is sent: this only picks the network card
            own = ipaddress.IPv4Address(probe.getsockname()[0])
    except OSError:
        return ''
    if not own.is_private or own.is_loopback:
        return ''
    hosts = [str(host) for host in ipaddress.ip_network(f'{own}/24', strict=False).hosts() if host != own]
    with ThreadPoolExecutor(64) as pool:
        return next((host for host, found in zip(hosts, pool.map(_is_console, hosts)) if found), '')
