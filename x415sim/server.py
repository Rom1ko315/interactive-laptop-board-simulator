"""HTTP on 127.0.0.1 around the pure layer in core/api.py: a thread that moves the time, a thread for long work, files from the disk."""
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .core.api import JSON, WATCHED, Api, dump
from .core.jobs import Jobs
from .core.pace import PATIENCE, Pace
from .files import HERE, LANGUAGES, load_board, load_recordings, load_strings, load_words, read

PAGES = {'/': ('web/index.html', 'text/html'), '/app.js': ('web/app.js', 'text/javascript'),
         '/deep.js': ('web/deep.js', 'text/javascript'), '/board.js': ('web/board.js', 'text/javascript'), '/passport.js': ('web/passport.js', 'text/javascript'),
         '/style.css': ('web/style.css', 'text/css')}
MAX_UPLOAD = 64 << 20
ENVIRONMENT = 'X415SIM_FIRMWARE'


def wanted_language(arguments):
    """--lang ru or --lang=ru among the arguments of a command, before anything else about them is known."""
    for i, argument in enumerate(arguments):
        value = argument[7:] if argument.startswith('--lang=') else arguments[i + 1] if argument == '--lang' and i + 1 < len(arguments) else None
        if value in LANGUAGES:
            return value
    return LANGUAGES[0]


# --- threads ------------------------------------------------------------------------------------------------------------------

class ThreadJobs(Jobs):
    """Long work in a thread of its own."""

    def _begin(self, job, work):
        def go():
            begun = time.time()
            try:
                for result in work():
                    self.note(job, result)
            except Exception as error:
                traceback.print_exc()
                self.failed(job, error)
            job['seconds'] = round(time.time() - begun, 1)
            job['running'] = False
        threading.Thread(target=go, daemon=True).start()


class Driver(threading.Thread):
    """Moves the time of the Sim. Everybody else talks to it through the Api, under the lock."""

    def __init__(self, words, lang='en'):
        super().__init__(daemon=True)
        self.lock = threading.RLock()
        self.jobs = ThreadJobs()
        self.api = Api(words, self.jobs, load_recordings, lang, self.lock)
        self.pace = Pace(self.api, time.perf_counter)

    sim = property(lambda self: self.api.sim)
    lab = property(lambda self: self.api.lab)
    rate = property(lambda self: self.api.rate, lambda self, value: setattr(self.api, 'rate', value))

    def run(self):
        while True:
            time.sleep(0.004)
            self.pace.turn()


# --- HTTP -----------------------------------------------------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    driver = None
    port = 8810
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def _send(self, code, kind, body):
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, code, **why):
        self._send(code, JSON, dump(why))

    def _local(self):
        """Only this computer, and only our own page: other sites must not press buttons here."""
        host = (self.headers.get('Host') or '').lower()
        return host in (f'127.0.0.1:{self.port}', f'localhost:{self.port}')

    def do_GET(self):
        if not self._local():
            return self._refuse(403, error='host')
        page = PAGES.get(urlparse(self.path).path)
        if page:
            return self._send(200, page[1], (HERE / page[0]).read_bytes())
        self._send(*self.driver.api.answer('GET', self.path))

    def do_POST(self):
        length = self.headers.get('Content-Length', '')
        if not length.isdigit() or int(length) > MAX_UPLOAD:
            self.close_connection = True
            return self._refuse(413, ok=False, code='big_file', error='size')
        body = self.rfile.read(int(length))         # read first: Windows resets a connection with unread data
        if not self._local() or self.headers.get('X-Simulator') != '1':
            return self._refuse(403, error='forbidden')
        self._send(*self.driver.api.answer('POST', self.path, body))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != 'win32'       # Windows would let two servers sit on one port and mix the answers

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):         # a closed tab is not an error
            super().handle_error(request, client_address)


def serve(port=8810, files=(), show=print, ready=None, lang='en'):
    driver = Driver(load_words(), lang)
    strings = driver.api.words[lang]
    words = strings['server']
    files = [f for f in files if f] or [f for f in os.environ.get(ENVIRONMENT, '').split(os.pathsep) if f]
    for path in files:
        try:
            with open(path, 'rb') as file:
                result = driver.lab.take(os.path.basename(path), file.read(MAX_UPLOAD + 1))
        except OSError as error:
            show(words['no_file'].format(path, error.strerror))
            continue
        if not result['ok']:
            show(words['bad_file'].format(path, strings['upload'][result['code']].format(result['detail'])))
            continue
        for info in result['found']:
            show(words['loaded'].format(info['version'] or info['label'], strings['verdict'][info['verdict']]))

    first = driver.lab.first()
    if first:
        driver.api.use(first['sha256'])
        show(words['started'].format(first['version'] or first['label'], strings['kin'][first['kin']]))
    else:
        show(words['no_firmware'])
    Handler.driver, Handler.port = driver, port
    try:
        server = Server(('127.0.0.1', port), Handler)
    except OSError as error:
        show(words['busy'].format(port, error.strerror))
        return 1
    driver.start()
    show(words['open'].format(port))
    if ready:
        ready(f'http://127.0.0.1:{port}')           # the port is open already, the page will wait for the first answer
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        show(words['bye'])
    finally:
        server.server_close()
    return 0
