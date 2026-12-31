"""The simulator as questions and answers: (method, path, body) -> (code, kind, bytes).

No sockets, threads, clocks or files. The server puts HTTP around it (server.py); a page that carries Python with it can call
``answer`` directly. Whoever owns the Sim moves its time; ``lock`` is for an owner with threads.

The state and everything else about a run is codes and numbers. Words are only in /strings.json, /api/word and the text of a
refusal, and there ``?lang=`` chooses them. So the language of a page can change nothing in the run.
"""
import contextlib
import json
from urllib.parse import parse_qs, urlparse

from ec_emulator.versions import RELEASES

from . import bits, lab, why
from .actions import BadAction
from .sim import OWN, Sim
from .work import Task

MAX_REQUEST = 4 << 20
WATCHED = ('bus', 'host', 'pins', 'interrupts')         # raw streams that run from the start; a fifth one is much louder, see Sim.raw_noise
JSON = 'application/json'


def dump(value):
    """Strict JSON: neither NaN nor half of a character can leave."""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8', 'replace')


def no_constants(name):
    raise ValueError(name)


class Api:
    def __init__(self, words, jobs, recordings=lambda: None, lang='en', lock=None):
        """``words``: language -> strings, ready; ``jobs``: see jobs.py; ``recordings``: gives the whole recordings when they are needed."""
        self.words, self.lang, self.jobs, self.recordings = words, lang, jobs, recordings
        self.lock = lock or contextlib.nullcontext()
        self.strings = words[lang]              # for the numbers of the board, they are the same in every language
        self.sim, self.lab = Sim(self.strings), lab.Lab(self.strings)
        self.sim.do(dict(do='raw', streams=list(WATCHED)))
        self.sim.raw_asked = False
        self.rate = 0.0                         # how fast the time goes really; the owner of the clock writes it here
        self.passports = {}                     # sha256 -> dict(items, done): they stay when another job comes

    def answer(self, method, target, body=b''):
        url = urlparse(target)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        words = self.words[query['lang'] if query.get('lang') in self.words else self.lang]
        reply = (self._get if method == 'GET' else self._post)(url.path, query, body, words)
        return (reply[1] if isinstance(reply, tuple) else 200, JSON, dump(reply[0] if isinstance(reply, tuple) else reply))

    # --- questions --------------------------------------------------------------------------------------------------------

    def _get(self, path, query, body, words):
        sim = self.sim
        if path == '/api/state':
            try:
                look = int(query.get('look') or '', 16)
            except ValueError:
                look = -1
            with self.lock:
                state = sim.state(query.get('stream', 'charger'), query.get('hood') == '1', look if 0 <= look < 0x20000 else None)
                return dict(state, rate=round(self.rate, 2))
        if path == '/strings.json':
            return words
        if path == '/api/word':
            try:
                register, word = int(query.get('reg', ''), 16), int(query.get('word', ''), 16) & 0xFFFF
            except ValueError:
                return dict(rows=[]), 400
            return dict(rows=bits.decode(words['bits'], register, word, words['format']))
        if path == '/api/shelf':
            return dict(shelf=self.lab.list(), links=[dict(bios=r.bios, url=r.url, size=r.size) for r in RELEASES.values()])
        if path == '/api/passport':
            return self.passports.get(query.get('sha256'), dict(items=[], done=False))
        if path == '/api/memory':
            try:
                at, count = int(query.get('at', '0'), 16), min(4096, int(query.get('n', '512')))
            except ValueError:
                return dict(error='address'), 400
            with self.lock:
                return dict(at=at, bytes=sim.memory(at, count), size=len(sim.image or b''), changed=[a for a in sim.patches if at <= a < at + count])
        if path == '/api/find':
            try:
                pattern = bytes.fromhex(query['hex']) if 'hex' in query else query.get('text', '').encode('latin-1', 'replace')
                start = int(query.get('at', '0'), 16)
            except ValueError:
                return dict(error='pattern'), 400
            with self.lock:
                return dict(at=sim.find(pattern, start, start >= 0x80000))
        if path == '/api/raw':
            since = int(query.get('since', '-1')) if query.get('since', '-1').lstrip('-').isdigit() else -1
            with self.lock:
                rows, skipped = sim.raw_rows(since, query.get('all') == '1')
                return dict(rows=rows, skipped=skipped, total=sim.raw_number, kept=sim.raw_kept, lost=sim.raw_lost,
                            streams=() if sim.raw_rests else sim.raw_streams, rests=sim.raw_rests)
        if path == '/api/job':
            return self.jobs.now
        if path == '/api/repro':
            with self.lock:
                return json.loads(json.dumps(sim.repro()))
        return dict(error='not found'), 404

    # --- orders -------------------------------------------------------------------------------------------------------------

    def _post(self, path, query, body, words):
        try:
            if path == '/api/upload':
                return self.lab.take(query.get('name', 'file').replace('\\', '/').rsplit('/', 1)[-1][:120], body)
            if len(body) > MAX_REQUEST:
                raise BadAction('size', '')
            action = json.loads(body or b'{}', parse_constant=no_constants)
            if not isinstance(action, dict):
                raise BadAction('action', '')
            if path == '/api/do':
                with self.lock:
                    self.sim.do(action)
                return dict(ok=True)
            if path == '/api/use':
                self.use(str(action.get('sha256')))
                return dict(ok=True)
            work = self.WORK.get(path)
            return dict(error='not found') if work is None else work(self, action), 200 if work else 404
        except BadAction as error:
            code, about = (*error.args, '')[:2]
            return dict(ok=False, code=code, about=about, error=words['errors'].get(code, code).format(about)), 400
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError, AttributeError):
            return dict(ok=False, code='action', about='', error=words['errors']['action'].format('')), 400

    def use(self, digest):
        """Start this image from the shelf."""
        image = self.lab.image(digest)
        if image is None:
            raise BadAction('image', '')
        with self.lock:
            self.sim.load(image, self.lab.shelf[digest]['info']['name'])
            self.sim.paused = False

    def _start(self, kind, given, sha256=None, revision='', hear=None, **more):
        with self.lock:
            return dict(ok=self.jobs.start(kind, Task(kind, self.strings, self.recordings, **given), sha256, revision, hear), **more)

    def _running(self):
        """The image that runs now with everything about it."""
        with self.lock:
            sim = self.sim
            if sim.image is None:
                raise BadAction('image', '')
            return sim.image, sim.image_info, dict(sim.patches), sim.revision

    def _check(self, action):
        image, info, *_ = self._running()
        return self._start('check', dict(image=image), info['sha256'])

    def _timeline(self, action):
        image, info, *_ = self._running()
        return self._start('timeline', dict(image=image, version=info['version']), info['sha256'])

    def _proof(self, action):
        image, info, *_ = self._running()
        with self.lock:
            saved = json.loads(json.dumps(self.sim.repro()))
        name = action.get('name')
        if not isinstance(name, str) or name not in OWN or not saved['complete']:
            raise BadAction('choice', 'name')
        return self._start('proof', dict(image=image, saved=saved, name=name), info['sha256'])

    def _removed(self, action):
        image, info, *_ = self._running()
        return self._start('removed', dict(image=image), info['sha256'], total=len(lab.REMOVABLE) + 1)

    def _why(self, action):
        image, info, patches, revision = self._running()
        name = action.get('question')
        if not isinstance(name, str) or name not in why.QUESTIONS:
            raise BadAction('choice', 'question')
        return self._start('why', dict(image=image, question=name, patches=patches), info['sha256'], revision)

    def _compare(self, action):
        a, b = self.lab.image(str(action.get('a'))), self.lab.image(str(action.get('b')))
        if a is None or b is None:
            raise BadAction('image', '')
        keyboard = '15' if action.get('keyboard') == '15' else '14'
        return self._start('compare', dict(a=a, b=b, keyboard=keyboard, names=[self.lab.shelf[action[x]]['info']['version'] for x in 'ab']))

    def _passport(self, action):
        """What this image can do, found out by reading and running it. ``long``: also what takes minutes of the model.
        Then the same questions to the native firmware, if it lies on the shelf, and what it answers otherwise."""
        digest = str(action.get('sha256'))
        image = self.lab.image(digest)
        if image is None:
            raise BadAction('image', '')
        info, record = self.lab.shelf[digest]['info'], dict(items=[], done=False, long=action.get('long') is True)
        native = next((entry for entry in self.lab.shelf.values() if entry['info']['kin'] == 'native' and entry['info']['verdict'] == 'runs'), None)
        other = native and native['info']['sha256']
        if native and other != digest:
            known = self.passports.get(other, {})
            native = dict(image=native['image'], info=native['info'], items=known['items'] if known.get('done') else None)
        else:
            native = None

        def hear(piece):
            if 'passport' in piece:
                record['done'] = True
            elif 'twin' in piece:
                self.passports[other] = dict(items=piece['twin'], done=True, long=False)
            elif 'native' in piece and 'progress' not in piece:
                record['native'] = piece['native']
            else:
                if 'progress' not in piece:
                    record['items'].append(piece)
                return piece
        answer = self._start('passport', dict(image=image, info=info, long=record['long'], native=native), digest, hear=hear)
        if answer['ok']:
            self.passports[digest] = record
        return answer

    WORK = {'/api/check': _check, '/api/timeline': _timeline, '/api/proof': _proof, '/api/why': _why, '/api/removed': _removed,
            '/api/compare': _compare, '/api/passport': _passport}
