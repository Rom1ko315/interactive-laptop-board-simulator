"""Long work, one piece at a time. A piece is what the generator yields: a result, or dict(progress=...) that replaces the one before.

Who turns the crank is not decided here. ``StepJobs`` waits for ``step()``, as a page in a browser would do between two frames;
the server has a thread for it (see ThreadJobs in server.py), a page without a server another worker (FarJobs in browser.py).
Everybody else sees only ``start`` and ``now``.
"""


class Jobs:
    def __init__(self):
        self.now = dict(kind=None, running=False, results=[], error=None, stamp=None, progress=None)
        self.number, self.hear = 0, None

    def start(self, kind, work, sha256=None, revision='', hear=None):
        """-> False while another one runs. ``work``: called without arguments, gives the pieces. ``sha256`` and ``revision``: which image with
        which changed bytes the answer is about. ``hear``: sees every piece first and gives back what is left of it for ``now``, or None."""
        if self.now['running']:
            return False
        self.number, self.hear = self.number + 1, hear
        self.now = job = dict(kind=kind, running=True, results=[], error=None, progress=None, started=self.number,
                              stamp=dict(sha256=sha256, revision=revision))
        self._begin(job, work)
        return True

    def _begin(self, job, work):
        raise NotImplementedError

    def note(self, job, result):
        if self.hear and job is self.now:
            result = self.hear(result)
            if result is None:
                return
        if 'progress' in result:
            job['progress'] = result
        else:
            job['results'].append(result)

    @staticmethod
    def failed(job, error):
        job['error'] = f'{type(error).__name__}: {error}'


class StepJobs(Jobs):
    def _begin(self, job, work):
        self.pieces = iter(work())

    def step(self):
        """One piece of the running work. -> is there more?"""
        job = self.now
        if not job['running']:
            return False
        try:
            self.note(job, next(self.pieces))
        except StopIteration:
            job['running'] = False
        except Exception as error:
            self.failed(job, error)
            job['running'] = False
        return job['running']
