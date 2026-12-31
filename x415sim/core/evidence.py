"""Words seen on the bus of a real X415EA on 31 December 2026, and the runs that must repeat them.

Only charger words, the numbers of two sensors and times are kept. The name of the real battery is not: what matters
is its seventh letter "d" and the digit after it, and the invented name in the options has the same.
Notation: W3F=0800 the controller wrote, R12=0108 it read, B18 it asked the battery for its cell 18, seconds from the start
of the recording. The whole recordings, row by row, are in recordings.json and are compared by timeline.py.
"""
from .actions import BEFORE
from .sim import Sim

START = 'W3F=0800 W12=0108 W14=0000 W15=0000 W3B=CE10 W37=9610 W3C=124E W3D=333F W39=0200'

# id: (recorded words, recorded gaps between chosen places of the list: (index, index, seconds))
RECORDED = {
    'start': (START + ' R12=0108 W12=0108 R3D=333F W3D=333B R12=0108 W12=0109 W14=0100 W15=20D0'
              ' R12=0109 W12=0109 R12=0109 W12=0108'
              ' W39=2200 R3D=333B W3D=333B R12=0108 W12=0109 R12=0109 W12=0108 W14=0140 W15=2190 W14=0E00',
              ((8, 9, 0.628), (18, 20, 0.998), (25, 27, 1.993), (28, 30, 2.989))),
    'unplug': ('R3D=333B W3D=333F R12=0108 W12=0108 R12=0108 W12=0109', ()),
    'plug': ('R12=0109 W12=0109 R3D=333F W3D=333B R12=0109 W12=0108 W14=0140 W15=2190 W14=0E00', ((6, 8, 3.665),)),
    'button': ('SFE=50 S0B=50 R12=0108 W12=0108', ()),
    'p41': ('W37=9E14 W3C=324E', ()),
    'unplug41': ('W37=9610 W3C=124E', ()),
    'plug41': ('W37=9E14 W3C=324E', ()),
    'asleep': (START + ' R12=0108 W12=0109 W39=2200 R3D=333F W3D=333F', ()),
    'awake': (START + ' R12=0108 W12=0108 R3D=333F W3D=333B R12=0108 W12=0109 W39=2200 R3D=333B W3D=333B'
              ' R12=0109 W12=0109 R12=0109 W12=0108 W14=0140 W15=2190 W14=0E00', ((8, 9, 0.628), (22, 24, 2.990))),
    'keys': ('r l 5 8 3', ()),
    # The battery is above 41 % and still asks for 0.32 A: half of its design capacity is ordered before the full current
    'step': ('W14=0140 B14 B18 B15 W14=0900 B14 B18 B15 B14 B15 W14=0E00', ((2, 4, 0.937),)),
}


# Was it written down before the recording? 'part' - only the first fifteen words, 'code' - found in the code of the firmware before anybody looked into the recording, 'second' - after one miss, 'order' - the right words, the wrong order
WHEN = {'start': 'part', 'unplug': 'second', 'plug': 'before', 'button': 'order', 'p41': 'before', 'unplug41': 'after',
        'plug41': 'after', 'asleep': 'after', 'awake': 'after', 'keys': 'before', 'step': 'code'}


RECORDED_WITH = 'X515EAU.204'          # this foreign build stood in the board on that day; its own one is X415EA.307
# What another firmware must do otherwise, and why that is no mistake: with its own firmware the keyboard prints right
WITHOUT_STEP = 'W14=0140 B14 B15 B14 B15 B14 B15 W14=0E00'
OTHERWISE = {('X415EA', 'keys'): 'g h t w o', ('X415EA', 'step'): WITHOUT_STEP, ('X515EA', 'step'): WITHOUT_STEP}


class Watch:
    """Runs a Sim and keeps every transfer, however short the lists for the page are."""

    def __init__(self, strings, image, **options):
        self.sim = Sim(strings, image, **{**BEFORE, **options})     # it waits for the button, its processor has a fixed temperature
        self.seen, self.last = [], -1

    def run(self, seconds):
        for _ in range(max(1, round(seconds / 0.2))):
            self.sim.advance(0.2)
            for e in self.sim.streams['all']:
                if e['n'] > self.last:
                    self.seen.append(e)
            self.last = max([self.last] + [e['n'] for e in self.sim.streams['all']])
        return self

    def do(self, wait, **action):
        self.sim.do(action)
        return self.run(wait)

    def set(self, wait, **values):
        return self.do(wait, do='set', values=values)

    def words(self, since=0.0, registers=None, sensor=False, asked=()):
        out = []
        for e in self.seen:
            if e['t'] < since:
                continue
            if e['who'] == 'charger' and e['word'] is not None and (not registers or e['reg'] in registers and e['kind'] == 'W'):
                out.append((e['t'], f"{e['kind']}{e['reg']:02X}={e['word']:04X}"))
            elif sensor and e['adr'] == 0x90 and e['reg'] in (0xFE, 0x0B) and e['kind'] != 'N':
                out.append((e['t'], f"S{e['reg']:02X}={e['bytes'].split()[-1]}"))
            elif e['who'] == 'battery' and e['reg'] in asked and e['kind'] == 'R':
                out.append((e['t'], f"B{e['reg']:02X}"))
        return out


def _compare(name, got, note=None):
    recorded, gaps = RECORDED[name]
    expected = recorded.split()
    words = [w for _, w in got]
    n = max(len(expected), len(words))
    marks = [i for i in range(n) if (expected[i:i + 1] or [None]) != (words[i:i + 1] or [None])]
    times = [dict(place=f'{expected[a]} → {expected[b]}', board=board,
                  sim=round(got[b][0] - got[a][0], 3) if b < len(got) else None) for a, b, board in gaps]
    return dict(id=name, board=expected, sim=words, matched=sum(a == b for a, b in zip(expected, words)), total=len(expected),
                ok=not marks, marks=marks, verdict='miss' if marks else 'match', when=WHEN[name], times=times, note=note)


def _otherwise(result, sim):
    """Another firmware is right when it does exactly what is known about it."""
    if ' '.join(result['sim']) == OTHERWISE.get((sim.image_info['model'], result['id'])):
        result.update(verdict='expected', times=[] if result['id'] == 'step' else result['times'])      # no step, no time of it
    return result


def as_recorded(board):
    """That day the board did take its adapter, so what somebody measures later must not change the comparison."""
    return {**board, 'values': {name: {**item, 'measured': None} for name, item in board['values'].items()}}


def check(strings, image):
    """All comparisons, about twenty seconds of work. Yields one result after another."""
    strings = {**strings, 'board': as_recorded(strings['board'])}
    w = Watch(strings, image, battery='silent', charge=14, computer='bios', autostart=True).run(6.6)        # nobody pressed the button that day
    w.set(8, battery='ok', charge=14)
    yield _compare('start', w.words())

    w = Watch(strings, image, charge=26).run(1)
    w.do(9, do='power', seconds=0.2)
    t = w.sim.now
    w.set(8.4, adapter=False)
    yield _compare('unplug', w.words(t))
    t = w.sim.now
    w.set(6, adapter=True)
    yield _compare('plug', w.words(t))

    w = Watch(strings, image, charge=32).run(8)
    t = w.sim.now
    silent = not any(e['adr'] == 0x90 for e in w.seen)
    w.do(3, do='power', seconds=0.2)
    yield _compare('button', w.words(t, sensor=True), 'sensor_silent' if silent else 'sensor_spoke')

    w = Watch(strings, image, charge=40.3, battery_speed=20).run(1)
    w.do(10, do='power', seconds=0.2)
    result = _compare('p41', w.words(1, (0x37, 0x3C)))
    first = next((e['t'] for e in w.seen if e['who'] == 'battery' and e['reg'] == 0x0D and e['word'] == 41), None)
    wrote = next((e['t'] for e in w.seen if e['who'] == 'charger' and e['kind'] == 'W' and e['word'] == 0x9E14), None)
    result['times'] = [dict(place='41% → W37=9E14', board=0.97, sim=round(wrote - first, 3) if first and wrote else None)]
    yield result
    w.set(3, battery_speed=1)
    t = w.sim.now
    w.set(6, adapter=False)
    yield _compare('unplug41', w.words(t, (0x37, 0x3C)))
    t = w.sim.now
    w.set(4, adapter=True)
    result = _compare('plug41', w.words(t, (0x37, 0x3C)))
    at = {b: a for a, b in reversed(w.words(t))}
    result['times'] = [dict(place='W12=0108 → W37=9E14', board=0.8, sim=round(at['W37=9E14'] - at['W12=0108'], 3) if len({'W37=9E14', 'W12=0108'} & set(at)) == 2 else None)]
    yield result

    w = Watch(strings, image, adapter=False, charge=32, autostart=True).run(4)
    yield _compare('asleep', w.words(), 'released' if w.sim.board is None else 'not_released')
    t = w.sim.now
    w.set(8, adapter=True)
    yield _compare('awake', w.words(t))

    w = Watch(strings, image, charge=60, keyboard='14').run(1)
    w.do(3, do='power', seconds=0.2)
    for name in 'GHTWO':
        w.do(0.4, do='key', name=name)
    yield _otherwise(_compare('keys', [(0, c) for c in w.sim.decoder.text]), w.sim)


def step(strings, image):
    """The step of 2.30 A when the adapter comes back above 41 %. It tells the foreign firmware from the one of this board.

    When the battery asks for the full current is decided by our model of it, so here it asks as it did in the recording:
    twice for 0.32 A, then for 3.65.
    """
    strings = {**strings, 'board': as_recorded(strings['board'])}
    w = Watch(strings, image, charge=44).run(1)
    w.do(9, do='power', seconds=0.2)
    w.set(8.4, adapter=False)
    begun = w.sim.now
    w.set(0.2, adapter=True, ask_manual=True, ask_current=0x0140, ask_voltage=0x2198)

    def words():
        """From the first charge on: before it the charger is still making up its mind about the adapter."""
        seen = [x for x in w.words(begun, asked=(0x14, 0x15, 0x18)) if x[1][0] == 'B' or x[1].startswith('W14')]
        first = next((i for i, (_, x) in enumerate(seen) if x == 'W14=0140'), len(seen))
        return seen[first:]
    while sum(x == 'B14' for _, x in words()) < 2 and w.sim.now < begun + 8:
        w.run(0.2)
    w.set(2, ask_current=0x0E3D)
    got = words()
    if 'W14=0E00' in (x for _, x in got):                   # the recording was cut there too
        got = got[:next(i for i, (_, x) in enumerate(got) if x == 'W14=0E00') + 1]
    return _otherwise(_compare('step', got), w.sim)


def everything(strings, image):
    yield from check(strings, image)
    yield step(strings, image)
