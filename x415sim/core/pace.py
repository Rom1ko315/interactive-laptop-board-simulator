"""How the time of the laptop follows the clock on the wall.

No clock here: the owner gives one and calls ``turn`` again and again. The server does it from a thread, a page without a server from
its worker. What a computer has no time for is dropped, never saved up, so after a hard second the laptop does not race to catch up.
"""
import traceback

SLOW, PATIENCE = 0.9, 3.0       # of the wanted speed; s: after so long the raw log has to go
WHOLE_SPEED = 100               # from here on "as fast as it can": there is nothing to be late for
WINDOW = 1.5                    # s of the clock over which the real speed is measured


class Pace:
    def __init__(self, api, clock, part=0.1, spell=0.04):
        """``part``: s of the model in one go, a question from the page waits so long at least; ``spell``: s of the clock for one turn."""
        self.api, self.clock, self.part, self.spell = api, clock, part, spell
        self.late = None                        # since when this computer does not keep up with the wanted speed
        self.last = clock()
        self.window = [(self.last, 0.0)]

    def turn(self):
        """As much of the model as the clock asks for and one spell allows. -> is there more to do at once?"""
        now, wanted = self.clock(), 0.0
        passed, self.last = min(0.25, now - self.last), now
        with self.api.lock:
            sim = self.api.sim
            try:
                if self.goes():
                    wanted = passed * sim.speed if sim.goal is None else 1000.0
                    deadline = now + self.spell
                    while wanted > 0 and self.clock() < deadline and not sim.paused:
                        part = min(wanted, self.part)
                        sim.advance(part)
                        wanted -= part
            except Exception:
                traceback.print_exc()
                sim.paused, sim.pause_reason = True, 'error'
            self.window.append((now, sim.now))
        while now - self.window[0][0] > WINDOW:
            self.window.pop(0)
        (t0, m0), (t1, m1) = self.window[0], self.window[-1]
        self.api.rate = max(0.0, (m1 - m0) / (t1 - t0)) if t1 > t0 else 0.0
        self.spare(now)
        return wanted > 0 and not sim.paused

    def goes(self):
        sim = self.api.sim
        return bool(not sim.paused and sim.image and not sim.crash)

    def spare(self, now):
        """This computer does not keep up: the raw log is stopped, unless a person has asked for it at this speed."""
        sim = self.api.sim
        slow = self.api.rate < SLOW * sim.speed and sim.speed < WHOLE_SPEED and sim.goal is None and sim.board and sim.raw_streams \
            and not (sim.paused or sim.raw_rests or sim.raw_asked or self.api.jobs.now['running'])
        self.late = None if not slow else self.late or now
        if slow and now - self.late > PATIENCE:
            with self.api.lock:
                sim.rest_raw(True)
