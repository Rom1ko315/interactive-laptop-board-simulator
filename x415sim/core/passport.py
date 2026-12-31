"""What a firmware image can do: read out of its bytes and found out by running it. Nothing is known here by the name of a build.

``items`` yields one finding after another: dict(id, how, value, ...).
    how     'both':  found by running it, and the instruction that decides was then found in the code
            'table': the address comes from the list of known builds (ec_emulator/versions.py), by fingerprint
            'code':  read in the bytes of this very image
            'run':   seen in a run; where it says how long we looked, nothing is claimed about later
    value   None: not found. Two images are compared by this field and by nothing else, see ``differences``.
Between the findings come dict(progress, id): how much is done and what is being looked for now.
"""
from ec_emulator import versions
from ec_emulator.x409ja import NO_KEY

from . import evidence, first, why
from .evidence import Watch
from .keyboard import LAYOUTS
from .sim import STAGES
from .windows import CELLS, PAGE, page_found

# Signals that are made late one by one, in the order of a start. H3 and H5 go to the chipset: there the firmware waits for its answer
WAITS = ('I4', 'I1', 'H3', 'I2', 'I3', 'H5')
LOOK, HOLD, BLIND = 5.0, 15.0, 270.0            # s of the model: how late a signal is, how long a held button and a silent processor are watched
COARSE = 64                                     # codes between two tries of the rating; a narrower step would be missed
SAME_ANYWAY = ('build', 'start', 'addresses')   # these differ between any two images and say nothing about what they do
STEPS = ('build', 'keys', 'windows', 'start', 'polls', 'typed', 'rating', 'charge', 'heat', *(f'wait_{line}' for line in WAITS), 'step', 'hold', 'fan', 'blind', 'addresses')


def items(strings, image, info, long=False):
    for i, name in enumerate(STEPS):
        yield dict(progress=round(i / len(STEPS), 3), id=name)
        if name.startswith('wait_'):
            yield dict(id=name, line=name[5:], **_wait(strings, image, name[5:]))
        elif name == 'blind' and not long:
            yield dict(id=name, how='run', value=None, skipped=True)
        else:
            yield dict(id=name, **FINDERS[name](strings, image, info))
    yield dict(progress=1.0, id=None)


def differences(mine, native):
    """-> ids of findings whose value is another one in the native image."""
    other = {item['id']: item['value'] for item in native}
    return [item['id'] for item in mine if item['id'] not in SAME_ANYWAY and not item.get('skipped') and item['id'] in other and item['value'] != other[item['id']]]


# --- read in the bytes ------------------------------------------------------------------------------------------------------

def _build(strings, image, info):
    return dict(how='code', value={k: info[k] for k in ('version', 'label', 'sha256', 'size', 'known', 'altered', 'kin', 'signature')})


def _addresses(strings, image, info):
    """Slow: the whole code is read. For a known build the search is made too, and the two answers stand side by side."""
    found = versions.search(image).found
    return dict(how='table' if info['known'] else 'code', value=[[name, address, found[name]] for name, address in info['addresses'].items()])


def _keys(strings, image, info):
    table = info['addresses']['key_table']
    if table is None:
        return dict(how='code', value=None)
    keyboard, fit = first.reads_as(image, table)
    codes = image[table:table + 128]
    return dict(how='code', at=table, value=dict(keyboard=keyboard if fit >= first.ENOUGH else None, letters=fit, empty=codes.count(NO_KEY), codes=codes.hex().upper()))


def _windows(strings, image, info):
    return dict(how='code', at=PAGE, value=len(CELLS) if page_found(bytes(image)) else None)


# --- seen in a run ------------------------------------------------------------------------------------------------------------

def _start(strings, image, info):
    probe = info['probe']
    return dict(how='run', from_list=info['known'], value=dict(code=probe['code'], first=probe.get('first'), main=probe.get('main')))


def _gap(times):
    """The usual pause between moments: the middle one."""
    gaps = sorted(b - a for a, b in zip(times, times[1:]))
    return round(gaps[len(gaps) // 2], 3) if gaps else None


def _polls(strings, image, info):
    """What the firmware says first, how often it asks the battery, and how it wakes one that keeps silent."""
    w = Watch(strings, image, charge=30).run(1)
    first_words = [x[1:] for _, x in w.words() if x[0] == 'W'][:9]
    w.do(9, do='power', seconds=0.2)
    asked = [e['t'] for e in w.seen if e['who'] == 'battery' and e['reg'] == 0x0D and e['kind'] == 'R' and e['t'] > 3]
    full = max((e['word'] for e in w.seen if e['who'] == 'charger' and e['reg'] == 0x14 and e['kind'] == 'W'), default=None)
    silent = Watch(strings, image, battery='silent', charge=30)
    silent.sim.do({'do': 'raw', 'streams': ['bus']})
    silent.run(2).do(5, do='power', seconds=0.2)
    calls = [t for _, t, _, text, _ in silent.sim.raw if text.startswith('START 16')]
    wake = [x[1:] for _, x in silent.words() if x[0] == 'W' and x[1:3] in ('14', '15') and not x.endswith('=0000')][:2]
    return dict(how='run', value=dict(words=first_words, period=_gap(asked), full=full, silent=[_gap([t for t in calls if t < 2]), _gap([t for t in calls if t > 4])], wake=wake))


def _typed(strings, image, info):
    """Every key of the keyboard that fits the table, one after another. -> those that do not type themselves."""
    table = info['addresses']['key_table']
    keyboard = first.reads_as(image, table)[0] if table is not None else '14'
    w = Watch(strings, image, charge=60, keyboard=keyboard).run(1)
    w.do(3, do='power', seconds=0.2)
    if not w.sim.running:
        return dict(how='run', value=None)
    places, other = LAYOUTS[keyboard], {}
    # After a place without a key the firmware takes the next key for a release, so they go last
    for name in sorted(places, key=lambda n: table is not None and image[table + 16 * places[n][1] + places[n][0]] == NO_KEY):
        w.sim.do({'do': 'type'})
        w.sim.do({'do': 'key', 'name': name})
        w.sim.advance(0.24)
        sent = next((n for k in w.sim.keys for n, pressed in k['names'] if pressed), None)
        if sent != name:
            other[name] = sent
    return dict(how='run', value=dict(keyboard=keyboard, keys=len(places), other=other))


def _rating(strings, image, info):
    """Which limit of current follows from which code of the divider. -> [[first code, word 3F], ...]"""
    known = {}

    def word(code):
        if code not in known:
            known[code] = next((w for r, w in why._run(strings, image, why.QUESTIONS['rating'], code, {})[0] if r == 0x3F), None)
        return known[code]
    steps, marks = [[0, word(0)]], [*range(0, 1024, COARSE), 1023]
    for low, high in zip(marks, marks[1:]):
        while word(low) != word(high):
            a, b = low, high
            while b - a > 1:
                middle = (a + b) // 2
                a, b = (middle, b) if word(middle) == word(low) else (a, middle)
            steps.append([b, word(b)])
            low = b
    return dict(how='run', runs=len(known), value=steps if any(w is not None for _, w in steps) else None)


def _edge(question):
    def find(strings, image, info):
        r = why.ask(strings, image, question)
        if not r['found']:
            return dict(how='run', runs=r['runs'], value=None)
        c = r.get('compare')
        return dict(how='both' if c else 'run', runs=r['runs'], at=c and c['address'], text=c and c['text'], value=dict(edge=r['edge'], good=r['good'], bad=r['bad'], words=r['words']))
    return find


def _late(strings, image, line, ms):
    """A start from the battery, when nothing is on yet, with one signal that comes so much later. -> (did it start?, stage while it waited)"""
    w = Watch(strings, image, charge=60, adapter=False)
    sim = w.sim
    sim.do({'do': 'wire', 'line': line, 'mode': 'late', 'value': ms})
    sim.advance(2.5)
    sim.do({'do': 'power', 'seconds': 0.2})
    sim.advance(0.5 + ms / 2000)
    stage = sim.status().get('stage') if not sim.running else None
    sim.advance(ms / 2000 + 3)
    return sim.running, stage if stage in STAGES else None


def _wait(strings, image, line):
    """How late may a signal be? -> stage in which it is waited for, and the longest delay after which the start still goes on.

    From the battery on purpose: there the start itself brings the supplies up. With the adapter in they come before the button, and
    a press while the firmware still waits for them is lost; that is no limit of its patience, a second press starts it.
    """
    ran, stage = _late(strings, image, line, LOOK * 1000)
    if ran:
        return dict(how='run', looked=LOOK, value=dict(stage=stage, limit=None))
    if not _late(strings, image, line, 0)[0]:
        return dict(how='run', looked=LOOK, value=None)         # it does not start here anyway, so nothing can be said
    low, high = 0, LOOK * 1000
    while high - low > 20:
        middle = (low + high) / 2
        low, high = (middle, high) if _late(strings, image, line, middle)[0] else (low, middle)
    return dict(how='run', looked=LOOK, value=dict(stage=stage, limit=round(low / 1000, 2)))


def _step(strings, image, info):
    """Is there a step between the first small current and the full one, when the adapter comes back above 41 %?"""
    got = [x for x in evidence.step(strings, image)['sim'] if x.startswith('W14=')]
    return dict(how='run', value=[x[1:] for x in got] or None)


def _hold(strings, image, info):
    """The chipset is dead and a finger stays on the button: does the firmware switch off by itself?"""
    w = Watch(strings, image, charge=60).run(1)
    w.do(4, do='power', seconds=0.2)
    sim = w.sim
    if not sim.running:
        return dict(how='run', looked=HOLD, value=None)
    sim.do({'do': 'set', 'values': {'chipset_silent': True}})
    begun = sim.now
    sim.do({'do': 'power', 'down': True})
    while sim.far('E0') and sim.now < begun + HOLD:
        sim.advance(0.1)
    return dict(how='run', looked=HOLD, value=dict(seconds=round(sim.now - begun) if not sim.far('E0') else None))


def _fan(strings, image, info):
    w = Watch(strings, image, charge=60, cpu_temp=60).run(1)
    w.do(14, do='power', seconds=0.2)
    sim = w.sim
    return dict(how='run', value=dict(own=bool(sim.fan_real)) if sim.running else None)


def _blind(strings, image, info):
    """The processor never says its temperature: when does the firmware give up?"""
    w = Watch(strings, image, charge=60, cpu_silent=True, battery_speed=0).run(1)
    w.do(2, do='power', seconds=0.2)
    sim = w.sim
    if not sim.running:
        return dict(how='run', looked=BLIND, value=None)
    begun = sim.now
    while sim.running and sim.now < begun + BLIND:
        sim.advance(0.5)
    return dict(how='run', looked=BLIND, value=dict(seconds=round(sim.now) if not sim.running else None))


FINDERS = {'build': _build, 'addresses': _addresses, 'keys': _keys, 'windows': _windows, 'start': _start, 'polls': _polls, 'typed': _typed, 'rating': _rating,
           'charge': _edge('charge'), 'heat': _edge('heat'), 'step': _step, 'hold': _hold, 'fan': _fan, 'blind': _blind}
