"""The simulator inside a page, without a server. web/worker.js starts Python in a worker of the browser and talks to one of these two:

    Front   carries the laptop: moves its time and answers what the server would have answered
    Back    does long work, in a second worker, so the laptop does not stand still meanwhile; stopped by ending that worker

Only numbers and text go in and out, never objects of Python: those would have to be freed by hand on the other side.
"""
import base64
import functools
import gc
import pickle
import time
import traceback

from .core.api import Api
from .core.board import Board415
from .core.jobs import Jobs
from .core.pace import Pace
from .core.work import Task
from .files import load_recordings, load_strings, load_words

PART, SPELL = 0.02, 0.03        # s of the model and of the clock: Python is slower here, and a question must not wait for long
HURRY, REST, IDLE = 0, 4, 40    # ms until the next turn: behind the clock; with it; nothing moves


def pack(value):
    """Both ends are this very file in two workers of one page, so pickle meets nothing foreign."""
    return base64.b64encode(pickle.dumps(value)).decode('ascii')


def unpack(text):
    return pickle.loads(base64.b64decode(text))


def tidy():
    """Free the old boards before a new one is made. A board holds 16 MB and refers to itself in rings, and Python, which counts objects and not
    their size, would let hundreds of MB of them lie; what a page has once taken from the browser it never gives back."""
    make = Board415.__init__
    if hasattr(make, '__wrapped__'):
        return

    @functools.wraps(make)
    def init(self, *given, **named):
        gc.collect()
        make(self, *given, **named)
    Board415.__init__ = init
    gc.collect()
    gc.freeze()                                 # words and code stay for ever, so they need not be looked through each time


class FarJobs(Jobs):
    """Long work somewhere else: ``send(number, text)`` takes a task there, its pieces come back through ``piece``."""

    def __init__(self, send):
        super().__init__()
        self.send = send

    def _begin(self, job, work):
        self.send(job['started'], pack((work.kind, work.given)))

    def _runs(self, number):
        return self.now['running'] and self.now['started'] == number

    def piece(self, number, text):
        if self._runs(number):                  # what is late belongs to a work that was cancelled
            what, value = unpack(text)
            if what == 'piece':
                self.note(self.now, value)
            elif what == 'error':
                self.now['error'] = value
            else:
                self.now.update(running=False, seconds=value)

    def lost(self, number, error):
        """The other worker is gone and will not answer."""
        if self._runs(number):
            self.now.update(running=False, seconds=0.0, error=error)

    def cancel(self):
        if self.now['running']:
            self.now.update(running=False, seconds=0.0, cancelled=True)


class Front:
    def __init__(self, send, clock=time.perf_counter):
        self.jobs = FarJobs(send)
        self.api = Api(load_words(), self.jobs, load_recordings)
        self.pace = Pace(self.api, clock, PART, SPELL)
        self.piece, self.lost, self.cancel = self.jobs.piece, self.jobs.lost, self.jobs.cancel

    def turn(self):
        """-> ms until the next one."""
        return HURRY if self.pace.turn() else REST if self.pace.goes() else IDLE

    def answer(self, method, target, body=None):
        body = b'' if body is None else body.encode() if isinstance(body, str) else body.to_bytes()
        return self.api.answer(method, target, body)[2].decode()


class Back:
    def __init__(self):
        self.strings = load_strings()           # only the numbers of the board are read there, they are the same in every language

    def work(self, text, say):
        """``say(text)`` takes one piece after another, the last one says how many seconds it took."""
        kind, given = unpack(text)
        begun = time.perf_counter()
        try:
            for piece in Task(kind, self.strings, load_recordings, **given)():
                say(pack(('piece', piece)))
        except Exception as error:
            traceback.print_exc()
            say(pack(('error', f'{type(error).__name__}: {error}')))
        say(pack(('end', round(time.perf_counter() - begun, 1))))
