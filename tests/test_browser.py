"""The simulator without a server: what the workers of a page call, and the folder that tools/build_site.py makes."""
import contextlib
import gc
import io
import json
import pathlib
import re
import tempfile
import unittest
import weakref
import zipfile

from tools import build_site
from x415sim import browser, server
from x415sim.core import images
from x415sim.core.api import Api
from x415sim.core.board import Board415
from x415sim.core.jobs import StepJobs
from x415sim.core.pace import PATIENCE, Pace

from .bench import Sim
from .test_simulator import IMAGE, ROOT, WORDS, needs_firmware

ORDERS = (('check', {}), ('removed', {}), ('why', dict(question='charge')), ('proof', dict(name='volts')), ('compare', None), ('passport', None))


class Clock:
    """A clock that goes only when somebody looks at it or works."""

    def __init__(self, look=0.0):
        self.now, self.look = 0.0, look

    def __call__(self):
        self.now += self.look
        return self.now


class Buffer:
    """What a file looks like when it comes from the page."""

    def __init__(self, data):
        self.data = data

    def to_bytes(self):
        return self.data


def ask(front, path, body=None):
    return json.loads(front.answer('GET' if body is None else 'POST', path, body))


class Workers(unittest.TestCase):
    def pair(self):
        """Both workers with a wire between them; long work waits in ``tasks`` until somebody turns it."""
        tasks = []
        front = browser.Front(lambda number, text: tasks.append((number, text)), Clock())
        return front, browser.Back(), tasks

    def test_answers_are_text(self):
        front, _, _ = self.pair()
        bare = Api(WORDS, StepJobs(), server.load_recordings)
        for path in ('/api/state', '/strings.json?lang=ru', '/api/shelf', '/nothing'):
            self.assertEqual(front.answer('GET', path), bare.answer('GET', path)[2].decode())
        self.assertFalse(ask(front, '/api/upload?name=a.bin', Buffer(bytes(5000)))['ok'])
        self.assertEqual(ask(front, '/api/do', '{"do":"nonsense"}')['code'], 'action')
        self.assertEqual(front.turn(), browser.IDLE)

    @needs_firmware
    def test_long_work_in_the_other_worker_gives_the_same(self):
        front, back, tasks = self.pair()
        near = Api(WORDS, StepJobs(), server.load_recordings)
        digest = images.sha256(IMAGE)
        for answer in (front.answer, lambda method, path, body: near.answer(method, path, body.data if isinstance(body, Buffer) else body.encode())):
            answer('POST', '/api/upload?name=x', Buffer(IMAGE))
            answer('POST', '/api/use', json.dumps(dict(sha256=digest)))
        for api in (front.api, near):
            api.sim.advance(1)
            api.sim.do({'do': 'move', 'name': 'volts', 'value': 7900})
            api.sim.do({'do': 'poke', 'address': 0x100, 'bytes': [1]})
            api.sim.advance(1)
        for kind, body in ORDERS[2:4]:
            with self.subTest(kind):
                self.assertTrue(ask(front, '/api/' + kind, json.dumps(body))['ok'])
                self.assertFalse(ask(front, '/api/' + kind, json.dumps(body))['ok'])            # one at a time
                near.answer('POST', '/api/' + kind, json.dumps(body).encode())
                while near.jobs.step():
                    pass
                number, text = tasks.pop()
                self.assertIsInstance(text, str)
                back.work(text, lambda piece: front.piece(number, piece))
                mine = ask(front, '/api/job')
                self.assertGreaterEqual(mine.pop('seconds'), 0)
                self.assertEqual(mine, json.loads(json.dumps(near.jobs.now)))

    @needs_firmware
    def test_a_passport_from_the_other_worker(self):
        """With a made-up answer: the real one is asked for in test_page, and it takes long."""
        front, _, tasks = self.pair()
        ask(front, '/api/upload?name=x', Buffer(IMAGE))
        digest = images.sha256(IMAGE)
        self.assertTrue(ask(front, '/api/passport', json.dumps(dict(sha256=digest)))['ok'])
        kind, given = browser.unpack(tasks[0][1])
        self.assertEqual((kind, given['image'], given['native'], given['long']), ('passport', IMAGE, None, False))
        for piece in (dict(progress=0.5, id='keys'), dict(id='keys', value=1), dict(passport=[]), dict(progress=0.1, id='build', native=True),
                      dict(native=dict(sha256='s', version='v', differs=['keys']))):
            front.piece(tasks[0][0], browser.pack(('piece', piece)))
        front.piece(tasks[0][0], browser.pack(('end', 2.5)))
        self.assertEqual(ask(front, '/api/passport?sha256=' + digest), dict(items=[dict(id='keys', value=1)], done=True, long=False, native=dict(sha256='s', version='v', differs=['keys'])))
        job = ask(front, '/api/job')
        self.assertEqual((job['results'], job['progress']['native'], job['seconds'], job['running']), ([dict(id='keys', value=1)], True, 2.5, False))

    def test_a_cancelled_work_says_nothing_more(self):
        front, _, _ = self.pair()
        front.jobs.start('why', type('Task', (), dict(kind='why', given={})))
        first = front.jobs.now['started']
        front.cancel()
        self.assertEqual((front.jobs.now['running'], front.jobs.now['cancelled']), (False, True))
        front.jobs.start('why', type('Task', (), dict(kind='why', given={})))
        front.piece(first, browser.pack(('piece', dict(id=1))))
        front.piece(first, browser.pack(('end', 1.0)))
        self.assertEqual((front.jobs.now['running'], front.jobs.now['results']), (True, []))
        front.lost(front.jobs.now['started'], 'gone')
        self.assertEqual((front.jobs.now['running'], front.jobs.now['error']), (False, 'gone'))

    def test_an_error_there_is_an_error_here(self):
        front, back, tasks = self.pair()
        front.jobs.start('nothing', type('Task', (), dict(kind='nothing', given={})))
        with contextlib.redirect_stderr(io.StringIO()):
            back.work(tasks[0][1], lambda piece: front.piece(tasks[0][0], piece))
        self.assertEqual((front.jobs.now['running'], front.jobs.now['error'][:8]), (False, 'KeyError'))


class Memory(unittest.TestCase):
    @needs_firmware
    def test_old_boards_do_not_pile_up(self):
        make = Board415.__init__
        self.addCleanup(gc.unfreeze)
        self.addCleanup(setattr, Board415, '__init__', make)
        browser.tidy()
        browser.tidy()                          # twice is once
        boards = []
        for _ in range(5):
            sim = Sim(WORDS['en'], IMAGE)
            sim.advance(0.05)
            boards.append(weakref.ref(sim.board))
        self.assertLessEqual(sum(board() is not None for board in boards), 2)


class Speed(unittest.TestCase):
    """The pace with a clock in our hands and a laptop that costs a known time."""

    def laptop(self, cost, speed=1.0):
        clock = Clock()
        api = Api(WORDS, StepJobs())
        sim = api.sim
        sim.image, sim.speed, sim.board = b'x', speed, True             # as if there were one
        sim.rest_raw = lambda on: setattr(sim, 'raw_rests', on)

        def advance(seconds):
            sim.ticks += round(seconds * 1000)
            clock.now += seconds * cost
        sim.advance = advance
        type(sim).now, old = property(lambda s: s.ticks / 1000), type(sim).now
        self.addCleanup(setattr, type(sim), 'now', old)
        return api, clock, Pace(api, clock, browser.PART, browser.SPELL)

    def go(self, pace, clock, seconds):
        end, longest = clock.now + seconds, 0.0
        while clock.now < end:
            begun = clock.now
            if not pace.turn():
                clock.now += 0.004
            longest = max(longest, clock.now - begun)
        return longest

    def test_a_fast_computer_goes_with_the_clock(self):
        api, clock, pace = self.laptop(0.5)
        longest = self.go(pace, clock, 10)
        self.assertAlmostEqual(api.sim.now, 10, delta=0.15)
        self.assertAlmostEqual(api.rate, 1.0, delta=0.05)
        self.assertLess(longest, 0.05)
        self.assertFalse(api.sim.raw_rests)

    def test_a_slow_one_says_so_and_saves_nothing_up(self):
        api, clock, pace = self.laptop(3.0)
        longest = self.go(pace, clock, PATIENCE + 3)
        self.assertAlmostEqual(api.rate, 1 / 3, delta=0.03)
        self.assertLess(longest, browser.SPELL + 3 * browser.PART + 0.01)       # so long a question waits at most
        self.assertTrue(api.sim.raw_rests)
        before = api.sim.now
        pace.api.sim.advance = lambda seconds: setattr(api.sim, 'ticks', api.sim.ticks + round(seconds * 1000))        # now it costs nothing
        self.go(pace, clock, 2)
        self.assertAlmostEqual(api.sim.now - before, 2, delta=0.3)              # and it does not race


class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        out = cls.out = pathlib.Path(cls.folder.name) / 'site'
        python = pathlib.Path(cls.folder.name) / 'python'
        python.mkdir()
        for name in build_site.PYODIDE_FILES:
            (python / name).write_bytes(b'not the real one')
        with contextlib.redirect_stdout(io.StringIO()):
            build_site.build(out, python, trust=True)
        cls.files = {str(p.relative_to(out)).replace('\\', '/'): p.read_bytes() for p in out.rglob('*') if p.is_file()}
        with zipfile.ZipFile(io.BytesIO(cls.files['core.zip'])) as archive:
            cls.inside = {name: archive.read(name) for name in archive.namelist()}

    def test_only_known_files_and_no_firmware(self):
        everything = {**self.files, **{'core.zip/' + k: v for k, v in self.inside.items()}}
        for name, data in everything.items():
            with self.subTest(name):
                self.assertRegex(name, r'(?:^|/)(?:[\w.-]+\.(?:html|js|mjs|css|json|py|md|txt|zip|wasm)|LICENSE|\.nojekyll)$')
                self.assertIsNone(images.NAME.search(data))                     # the mark of the controller inside every image
                self.assertNotIn(b'_FVH', data)                                 # a volume of a BIOS
                self.assertIsNone(re.search(rb'(?i)[a-z]:[\\/]users[\\/]', data))
        self.assertLess(len(self.files['core.zip']), 600_000)
        self.assertNotIn('x415sim/server.py', self.inside)

    def test_a_file_that_is_not_the_real_pyodide_stops_the_build(self):
        with self.assertRaises(SystemExit):
            build_site.build(self.out, self.out.parent / 'python')

    def test_nothing_is_built_inside_the_project(self):
        with self.assertRaises(SystemExit):
            build_site.build(ROOT / 'site', self.out.parent / 'python', trust=True)
        self.assertFalse((ROOT / 'site').exists())

    def test_the_site_begins_in_english(self):
        self.assertIn(b"${lang || 'en'}", self.files['site.js'])
        self.assertNotIn(b'navigator.language', self.files['site.js'])

    def test_words_are_ready_before_python(self):
        for lang in WORDS:
            self.assertEqual(self.files[f'strings_{lang}.json'], Api(WORDS, StepJobs()).answer('GET', '/strings.json?lang=' + lang)[2])
        first, bare = json.loads(self.files['first.json'])['answers'], browser.Front(lambda *_: None)
        self.assertEqual(first['/api/state'], ask(bare, '/api/state?stream=all&hood=1'))
        self.assertEqual(set(first), {'/api/state', '/api/shelf', '/api/job', '/api/passport'})

    def test_the_page_is_the_same_and_asks_nobody_else(self):
        page = self.files['index.html'].decode()
        for name in ('app.js', 'deep.js', 'board.js', 'passport.js', 'style.css'):
            self.assertEqual(self.files[name], (ROOT / 'x415sim' / 'web' / name).read_bytes())
            self.assertIn(name, page)
        policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)[1]
        self.assertTrue(policy.startswith("default-src 'none';"))
        self.assertNotRegex(policy, r'https?:|\*|(?<!wasm-)unsafe-eval')
        self.assertIsNone(re.search(r'(?:src|href)="(?:/|https?:)', page))      # it may lie in a folder of a bigger site
        self.assertLess(page.index('Content-Security-Policy'), page.index('<script'))

    def test_the_server_knows_nothing_of_it(self):
        self.assertFalse({'/site.js', '/worker.js', '/old.js'} & set(server.PAGES))
        self.assertNotIn('site.js', (ROOT / 'x415sim' / 'web' / 'index.html').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
