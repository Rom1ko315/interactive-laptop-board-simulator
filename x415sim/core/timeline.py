"""Whole recordings of a logic analyser against the firmware, line by line and by time.

No files here: the caller brings the recordings (``recordings.json``). One of them is dict(name, seconds, rows, scenario, expect),
a row is [second, text], and a text is what was on the wires:
    '12 3F 00 08'       the controller wrote: address, command, data
    '16 0D > 29 00'     it read: before '>' its own bytes, after it the answer of the device
    '16 !'              nobody answered
    'PLT_RST#=1'        an edge of a line
Two ways to ask:
    'tape'      battery and charger answer what was recorded: does the firmware do the same with the same answers?
    'model'     only charge and temperature come from the recording, then the model answers: is the board around it like the real one?
Compared is what the firmware decides (what it asks and writes, its pins) and what the board decides (PLT_RST#), never an answer.
"""
import bisect

from .actions import BEFORE
from .board import BATTERY, CHARGER
from .evidence import RECORDED_WITH, as_recorded
from .sim import TICK, Sim

TOLERANCE = 0.045                               # s for one row, after the clocks have been brought together
OFTEN = 30                                      # a row seen so many times is the poll of every second, any other is a reaction
PINS = {'H3': 'PM_RSMRST#', 'E0': 'SUSB_EC#'}   # outputs of the controller that the analyser saw
PLACES = {0x16: BATTERY, 0x12: CHARGER}
POLL = '16 03'                                  # the poll of the battery begins with this read
PART = 50                                       # ticks between two reports of progress
WAYS = ('tape', 'model')


# --- rows ---------------------------------------------------------------------------------------------------------------

def text_of(transfer):
    """A transfer from the log of the bus as a row; None: nothing was on the wires."""
    if getattr(transfer, 'fault', None):
        return None
    address = transfer.address << 1
    if not transfer.answered:
        return f'{address:02X} !'
    if transfer.protocol == 'i2c':
        sent = [address, *transfer.written]
    else:
        sent = [address, *([] if transfer.command is None else [transfer.command]), *([] if transfer.is_read else transfer.written)]
    text = ' '.join(f'{b:02X}' for b in sent)
    return text + ' > ' + ' '.join(f'{b:02X}' for b in transfer.read) if transfer.read else text


def parse(text):
    """-> address, command or None, bytes written, answer or None."""
    head, mark, tail = text.partition('>')
    sent = [int(b, 16) for b in head.replace('!', '').split()]
    return sent[0], sent[1] if len(sent) > 1 else None, tuple(sent[2:]), tuple(int(b, 16) for b in tail.split()) if mark else None


def key(text):
    """The part of a row that is compared: without the answer of the device."""
    if '=' in text or '!' in text:
        return text
    address, command, written, answer = parse(text)
    place = f'{address:02X}' if command is None else f'{address:02X} {command:02X}'
    return f'R {place}' if answer is not None else f'W {place}=' + ''.join(f'{b:02X}' for b in reversed(written))


# --- a simulator that writes down what the analyser would have seen ----------------------------------------------------------

class Tape:
    """A device that answers what was recorded; what is not in the recording the model answers."""

    def __init__(self, device, reads, clock):
        self.device, self.reads, self.clock = device, reads, clock

    def __getattr__(self, name):
        return getattr(self.device, name)

    def _recorded(self, command):
        if command not in self.reads:
            return None
        times, answers = self.reads[command]
        return answers[max(0, bisect.bisect_right(times, self.clock() + 0.02) - 1)]

    def read(self, command, count):
        data = self._recorded(command)
        return self.device.read(command, count) if data is None else (list(data) + [255] * count)[:count]

    def read_block(self, command):
        data = self._recorded(command)
        return self.device.read_block(command) if data is None else list(data[1:])


class Analyser(Sim):
    """A Sim with a logic analyser on it. ``tapes``: recorded answers, address -> command -> (times, answers)."""

    def __init__(self, strings, image, tapes=None, **options):
        self.rows, self.tapes, self._reset = [], tapes or {}, 0
        super().__init__(strings, image, **{**BEFORE, **options})

    def _wire(self):
        super()._wire()
        board = self.board
        for address, place in PLACES.items() if board else ():
            device = board.smbus.devices.get(place)
            if device is not None and address in self.tapes:
                board.smbus.devices[place] = Tape(device, self.tapes[address], lambda b=board: self.offset + b.time)

    def _transfer(self, t):
        text = text_of(t)
        if text is not None:
            self.rows.append((self.offset + t.time, text))
        super()._transfer(t)

    def _drain(self):
        for t, kind, *rest in self.board.events if self.board else ():
            if kind == 'output' and rest[0] in PINS:
                self.rows.append((self.offset + t, f'{PINS[rest[0]]}={rest[1]}'))
            elif kind == 'chipset' and 'PLTRST#=' in str(rest[0]):
                level = int(str(rest[0]).split('PLTRST#=')[1][0])
                if level != self._reset:
                    self._reset = level
                    self.rows.append((self.offset + t, f'PLT_RST#={level}'))
        super()._drain()


def tapes_of(rows, to_sim):
    """The recorded answers of battery and charger, in the time of the simulator."""
    out = {}
    for t, text in rows:
        if '=' in text or '>' not in text:
            continue
        address, command, _, answer = parse(text)
        if address in PLACES and command is not None:
            times, answers = out.setdefault(address, {}).setdefault(command, ([], []))
            times.append(to_sim(t))
            answers.append(answer)
    return out


def battery_options(rows):
    """What the model of the battery takes from a recording: charge, temperature and the two names, as they were at its beginning."""
    first = {}
    for _, text in rows:
        if text.startswith('16 ') and '>' in text:
            _, command, _, answer = parse(text)
            first.setdefault(command, answer)
    out = {}
    if 0x0D in first:
        out['charge'] = float(min(100, int.from_bytes(first[0x0D], 'little')))
    if 0x08 in first:
        out['battery_temp'] = max(-20, min(90, round(int.from_bytes(first[0x08], 'little') / 10 - 273.15)))
    for command, option in ((0x20, 'maker'), (0x21, 'battery_name')):
        if command in first:
            out[option] = bytes(first[command][1:]).decode('ascii', 'replace')[:16]
    return out


def simulate(strings, image, seconds, options, steps, tapes=None):
    """``steps``: [(second, action)]. Yields the share that is done, returns the rows."""
    sim, todo = Analyser(strings, image, tapes, **options), sorted(steps, key=lambda s: s[0])
    ticks, total = 0, round(seconds / TICK)
    while ticks < total:
        while todo and round(todo[0][0] / TICK) <= ticks:
            sim.do(todo.pop(0)[1])
        upto = max(ticks + 1, min(total, ticks + 10, round(todo[0][0] / TICK) if todo else total))
        sim.advance((upto - ticks) * TICK)
        if ticks // PART != upto // PART:
            yield min(1.0, upto / total)
        ticks = upto
    return sorted(sim.rows, key=lambda r: r[0])


# --- the comparison ----------------------------------------------------------------------------------------------------------

def match(sim_rows, rows, t0, drift, begin, end):
    """Rows of both sides with the same key and nearly the same time. The offset follows every pair that was found.

    -> pairs [(i of the simulator, j of the recording)], [i without a pair], [j without a pair]
    """
    sim = [(i, t, key(x)) for i, (t, x) in enumerate(sim_rows) if begin - TOLERANCE <= t0 + t * (1 + drift) <= end]
    recorded, used = [(t, key(x)) for t, x in rows], [False] * len(rows)
    offset, first, pairs, alone = t0, 0, [], []
    for i, t, k in sim:
        expect = t * (1 + drift) + offset
        while first < len(recorded) and (used[first] or recorded[first][0] < expect - TOLERANCE):
            first += 1
        found, j = None, first
        while j < len(recorded) and recorded[j][0] <= expect + TOLERANCE:
            if not used[j] and recorded[j][1] == k:
                found = j
                break
            j += 1
        if found is None:
            alone.append(i)
        else:
            used[found] = True
            pairs.append((i, found))
            offset = recorded[found][0] - t * (1 + drift)
    return pairs, alone, [j for j in range(len(recorded)) if not used[j] and begin <= recorded[j][0] <= end]


def first_time(rows, wanted, after=0.0):
    return next((t for t, x in rows if t >= after and key(x) == wanted), None)


def period(rows, since=0.0):
    """Seconds between two polls of the battery; the uneven ones at a start do not count."""
    times = [t for t, x in rows if x.startswith(POLL) and t >= since]
    gaps = sorted(b - a for a, b in zip(times, times[1:]) if 0.5 < b - a < 1.5)
    middle = gaps[len(gaps) // 4:len(gaps) - len(gaps) // 4]
    return sum(middle) / len(middle) if len(gaps) >= 3 else None


def _reaction(moment):
    return moment.get('mark') or moment['edge']


def fit(strings, image, record, way='tape'):
    """Find anew when a person did what no channel shows, and how the two clocks run. Three times the work of ``compare``.

    ``scenario``: options of the Sim; anchor 'words' (the start of the firmware was recorded) or 'phase' (a laptop that
    already runs, ``warm`` seconds of ``history`` go before the first row); moments [dict(name, action, near, lag, and
    mark or edge)]: the action is placed so that this reaction falls on its place in the recording.
    -> dict(t0, drift, moments) for the field ``fixed``
    """
    scenario, rows = record['scenario'], record['rows']
    options, moments, warm = _options(record, way), scenario['moments'], scenario.get('warm', 0.0)
    start, drift = 'W 12 3F=0800', -0.0046
    by_words = scenario['anchor'] == 'words'
    t0 = first_time(rows, start) - 0.03 if by_words else rows[0][0] - warm * (1 + drift)
    seen = [first_time(rows, _reaction(m), m['near'] - 1.0) for m in moments]
    placed = [((at - t0) / (1 + drift) - m['lag']) for m, at in zip(moments, seen)]
    for _ in range(2):
        placed = [round(at / TICK) * TICK for at in placed]
        draft = finish(simulate(strings, image, (record['seconds'] - t0) / (1 + drift), options, _steps(scenario, placed)))
        drift = period(rows) / period(draft, warm + 3.0) - 1
        mine, theirs = ((first_time(r, start) if by_words else next(t for t, x in r if x.startswith(POLL) and t >= since))
                        for r, since in ((draft, warm), (rows, 0.0)))
        t0 = theirs - mine * (1 + drift)
        for n, m in enumerate(moments):
            want, got = (seen[n] - t0) / (1 + drift), first_time(draft, _reaction(m), placed[n] - 0.5)
            placed[n] = want - m['lag'] if got is None else placed[n] + want - got
    return dict(t0=t0, drift=drift, moments=[round(at / TICK) * TICK for at in placed])


def finish(work):
    """The answer of a generator whose progress nobody watches."""
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


def _options(record, way):
    return {**(battery_options(record['rows']) if way == 'model' else {}), **record['scenario']['options']}


def _steps(scenario, placed):
    return [*map(tuple, scenario.get('history', ())), *((at, m['action']) for m, at in zip(scenario['moments'], placed))]


def compare(strings, image, record, way='tape', fixed=None):
    """One recording, one run. Yields the share that is done, returns a dict for JSON. ``fixed``: from ``fit``, else as saved."""
    rows, scenario = record['rows'], record['scenario']
    fixed = fixed or record['expect'][way]['fixed']
    t0, drift, moments = fixed['t0'], fixed['drift'], scenario['moments']
    begin, end = rows[0][0], record['seconds'] - 2 * TOLERANCE
    tapes = tapes_of(rows, lambda t: (t - t0) / (1 + drift)) if way == 'tape' else None
    sim_rows = yield from simulate(strings, image, (record['seconds'] - t0) / (1 + drift), _options(record, way), _steps(scenario, fixed['moments']), tapes)
    pairs, only_sim, only_board = match(sim_rows, rows, t0, drift, begin, end)
    keys = [key(x) for _, x in rows]
    placed = [first_time(rows, _reaction(m), m['near'] - 1.0) for m in moments]
    fitted = {j for j, (t, _) in enumerate(rows) for m, at in zip(moments, placed) if keys[j] == _reaction(m) and abs(t - at) < 0.004}
    often = {k for k in set(keys) if keys.count(k) >= OFTEN}
    paired, inside = {j for _, j in pairs}, [j for j, (t, _) in enumerate(rows) if begin <= t <= end and j not in fitted]

    def score(chosen):
        return [sum(j in paired for j in chosen), len(chosen)]
    problems = [(t0 + sim_rows[i][0] * (1 + drift), 'sim', key(sim_rows[i][1])) for i in only_sim]
    problems += [(rows[j][0], 'board', keys[j]) for j in only_board if j not in fitted]
    matched, total = score(inside)
    return dict(id=record['id'], way=way, matched=matched, total=total, poll=score([j for j in inside if keys[j] in often]),
                reactions=score([j for j in inside if keys[j] not in often]), fitted=len(fitted), drift=round(100 * drift, 2),
                worst=round(max(abs(rows[j][0] - t0 - sim_rows[i][0] * (1 + drift)) for i, j in pairs), 3) if pairs else None,
                problems=[dict(t=round(t, 3), side=side, row=row) for t, side, row in sorted(problems)])


NOT_EXPLAINED = ('W 16 02=00E4',)            # 0.29 s after the reset is released the board writes this to the battery, the simulator never does
STEP = ('R 16 18', 'W 12 14=0900')          # the step of 2.30 A, see evidence.step
BY_BATTERY = ('R 16 18', 'R 12 37', 'W 12 37', 'R 12 3C', 'W 12 3C', 'W 12 14')        # what follows the charge and the wishes of the battery


def _why(problem, way, same):
    """What is known about a row without a pair: a code for the strings, 'new' = nobody has seen it yet."""
    row = problem['row']
    if row in NOT_EXPLAINED:
        return 'unknown'
    if not same and row in STEP and problem['side'] == 'board':
        return 'step'
    return 'battery' if way == 'model' and row.split('=')[0] in BY_BATTERY else 'new'


def judge(result, record, version):
    """Is it as good as when the recordings were taken in? ``other``: this firmware did not stand in the board that day."""
    known, same = record['expect'][result['way']], (version or '').split('.', 1)[-1] == RECORDED_WITH
    for problem in result['problems']:
        problem['why'] = _why(problem, result['way'], same)
    worse = result['matched'] < known['matched'] or len(result['problems']) > known['problems']
    return dict(result, verdict='other' if not same else 'worse' if worse else 'known')


def check(strings, image, version, recordings, ways=WAYS):
    """All recordings, first with recorded answers, then with the model. Yields dict(progress) and, one by one, the results."""
    strings = {**strings, 'board': as_recorded(strings['board'])}
    work = [(way, record) for way in ways for record in recordings['records']]
    lengths = [record['seconds'] for _, record in work]
    for n, (way, record) in enumerate(work):
        run = compare(strings, image, record, way)
        while True:
            try:
                share = next(run)
            except StopIteration as done:
                yield judge(done.value, record, version)
                break
            yield dict(progress=(sum(lengths[:n]) + share * lengths[n]) / sum(lengths), id=record['id'], way=way)
