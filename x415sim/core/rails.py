"""Supplies of the board: who switches whom, how long it takes, what is ready and what a multimeter shows.

A model made from data sheets and the boardview, not from measurements; every number lives in board_values.json.
Two views of the same rules: ``solve`` says where everything ends up, ``Rails`` walks there in model time. A rise that was
planned is cancelled as soon as its reason has gone.

Lines of the controller keep their pin names (E3 is the command 5VSUS_ON); supplies have the names from the boardview.
"""

# supply: (what it needs; number with its rise time or None = with its source)
NEEDS = {
    '5VSUS': (lambda s: s.line('E3'), 't_rise'),
    '3VA_DSW': (lambda s: s.line('E5'), 't_rise'),
    '12VSUS': (lambda s: s.up('5VSUS') and s.up('3VA_DSW'), None),              # a pump on the switch of the 3.3 V channel
    '3VSUS': (lambda s: s.line('E4') and s.up('3VA_DSW'), None),
    '1V8SUS': (lambda s: s.line('E4') and s.up('3VA_DSW'), 't_rise'),
    'VCCIN_AUX': (lambda s: s.net('I1') and s.up('3VSUS'), 't_aux'),
    '2V5': (lambda s: s.line('E2') and s.up('5VSUS') and s.up('3VA_DSW'), 't_2v5_up'),
    '1V2': (lambda s: s.line('E2') and s.line('S4') and s.up('5VSUS'), 't_1v2'),
    '3VS': (lambda s: s.line('E0') and s.up('12VSUS') and s.up('3VA_DSW'), 't_3vs'),
    '5VS': (lambda s: s.line('E0') and s.up('12VSUS') and s.up('5VSUS'), 't_3vs'),
    '1V8S': (lambda s: s.line('E0') and s.up('12VSUS') and s.up('1V8SUS'), 't_3vs'),
    'CORE': (lambda s: s.net('I2') and s.up('3VS'), None),
    'VTT': (lambda s: s.up('1V2') and s.net('I2'), None),
}
# "Ready" lines: what must be there. The first four reach the controller, the time in ms is counted from the command.
READY = {
    'I4': (('E3', 'E5'), lambda s: s.up('5VSUS') and s.up('3VA_DSW')),
    'I1': (('E4',), lambda s: s.up('3VSUS') and s.up('1V8SUS')),
    'PG_1V2': ((), lambda s: s.up('1V2')),
    'PG_2V5': (('E2',), lambda s: s.up('2V5')),             # the voltage is there long before its chip says so
    'PG_AUX': ((), lambda s: s.up('VCCIN_AUX')),
    'I2': (('E0',), lambda s: s.up('3VS') and s.pulled() and not held_by(s)),
    'I3': (('I2',), lambda s: s.up('CORE')),
}
DIODES = ('I4', 'I1', 'PG_1V2', 'PG_2V5', 'PG_AUX', 'S3')       # six lines pull "all ready" down through diodes
FALL = {'VCCIN_AUX': 3.0}                                       # ms; the others follow at once

# What can be broken: part -> kinds. A supply: 'dead' its chip has no power of its own, 'en' its enable pin is cut off,
# 'short' its output is shorted. A ready line: 'held' something keeps it low, 'pull' its pull-up is gone.
FAULTS = {
    '5VSUS': ('dead', 'en', 'short'), '3VA_DSW': ('dead', 'en', 'short'), '12VSUS': ('dead',), '3VSUS': ('dead', 'en', 'short'),
    '1V8SUS': ('dead', 'en', 'short'), 'VCCIN_AUX': ('dead', 'en'), '2V5': ('dead', 'en', 'short'), '1V2': ('dead', 'en', 'short'),
    '3VS': ('dead', 'short'), '5VS': ('dead', 'short'), '1V8S': ('dead',), 'CORE': ('dead', 'en'), 'VTT': ('dead',),
    'I4': ('held',), 'I1': ('held',), 'PG_1V2': ('held',), 'PG_2V5': ('held',), 'PG_AUX': ('held',), 'I2': ('held', 'pull'), 'I3': ('held',),
}
# Chips that switch off for good when their output is shorted -> ms in which a start is not looked at yet, by the data sheets
LATCH = {'5VSUS': 1.3, '3VA_DSW': 1.3, '1V8SUS': 3.0, '1V2': 5.0}
ENABLE = {'5VSUS': 'E3', '3VA_DSW': 'E5', '1V8SUS': 'E4', '1V2': 'E2'}
DRAGS = {'3VSUS': '3VA_DSW', '3VS': '3VA_DSW', '5VS': '5VSUS'}  # behind a plain switch a short is a short of the source


def held_by(s):
    """Which of the six lines keep "all ready" down now."""
    return [line for line in DIODES if not s.joined(line) and not (s.line('S3') if line == 'S3' else s.net(line))]


class _View:
    """The rules look at the board through this."""

    def __init__(self, lines, faults):
        self.lines, self.faults = lines, faults

    def line(self, name):
        return self.lines.get(name) == 1

    def pulled(self):
        return self.faults.get('I2') != 'pull'

    def joined(self, line):
        """Is it soldered to "all ready"? Then the diode between them has the same wire on both sides and holds nothing."""
        return False


class _Final(_View):
    def __init__(self, lines, faults, nets):
        super().__init__(lines, faults)
        self.on, self.nets = {}, nets

    def up(self, name):
        return self.on.get(name, False)

    def net(self, name):
        return self.on.get(name, False) and self.nets.get(name, 1) != 0


def solve(lines, faults=None, nets=None):
    """Where the board ends up. ``lines``: levels of the commands at the board, S3 and S4 of the chipset (None = hangs).

    ``nets``: ready lines held at 0 by somebody else. -> {supply or ready line: is it there}
    """
    s = _Final(lines, faults or {}, nets or {})
    while True:
        before = dict(s.on)
        for name, (needs, _) in NEEDS.items():
            broken = s.faults.get(name) or any(s.faults.get(child) == 'short' and NEEDS[child][0](s) for child, source in DRAGS.items() if source == name)
            s.on[name] = bool(not broken and needs(s))
            if broken and name in DRAGS.values():       # the short comes with the switch and goes with it: the latch keeps it off
                s.faults = {**s.faults, name: s.faults.get(name) or 'short'}
        for name, (_, needs) in READY.items():
            s.on[name] = bool(s.faults.get(name) != 'held' and needs(s))
        if s.on == before:
            return s.on


class Rails(_View):
    """The same in time. ``board`` gives ``time``, ``after``, ``at_board(line)``, ``net(line)`` and hears ``ready(line, level)``."""

    def __init__(self, board, times, faults, missing):
        super().__init__({}, faults)
        self.board, self.times, self.missing = board, times, missing
        self.on = dict.fromkeys((*NEEDS, *READY), False)
        self.target, self.turn, self.since = dict(self.on), dict.fromkeys(self.on, 0), {}
        self.latched, self.fighting = set(), {}
        self.busy = self.again = False

    # what the rules ask
    def line(self, name):
        return self.board.at_board(name) == 1

    def up(self, name):
        return self.on[name]

    def joined(self, line):
        return line in self.board.one_wire('I2')

    def net(self, name):
        return bool(self.board.net(name)) if name in ('I1', 'I2', 'I3', 'I4') else self.on[name]

    def update(self):
        """Something has changed: work everything out again."""
        if self.busy:
            self.again = True
            return
        self.busy = True
        try:
            for _ in range(60):
                self.again = False
                moved = [self._supply(name) for name in NEEDS] + [self._ready(name) for name in READY]
                if not any(moved) and not self.again:
                    break
        finally:
            self.busy = False
        self.board.settled()

    def _supply(self, name):
        needs, time = NEEDS[name]
        wants, fault = bool(needs(self)), self.faults.get(name)
        if name in ENABLE and name in self.latched and not (self.line(ENABLE[name]) and (name != '1V2' or self.line('S4') and self.up('5VSUS'))
                                                          and (name != '1V8SUS' or self.up('3VA_DSW'))):
            self.latched.discard(name)              # its enable or its own power went away: the chip may try again
        if wants and fault == 'short':
            if name in DRAGS:
                self._latch(DRAGS[name])
            elif name in LATCH and name not in self.latched and name not in self.fighting:
                turn = self.fighting[name] = object()
                self.board.after(LATCH[name] / 1000, lambda: self._gives_up(name, turn))
        elif name in self.fighting:
            del self.fighting[name]
        return self._go(name, wants and not fault and name not in self.latched, self.times.get(time, 0.0) if time else 0.0, FALL.get(name, 0.0))

    def _gives_up(self, name, turn):
        if self.fighting.get(name) is turn:
            del self.fighting[name]
            self._latch(name)
            self.update()

    def _latch(self, name):
        if name not in self.latched:
            self.latched.add(name)
            self.again = True
            self.board.note('rail', 'latched', name)

    def _ready(self, name):
        commands, needs = READY[name]
        begun = bool(commands) and all(self.net(c) if c[0] == 'I' else self.line(c) for c in commands)
        if not begun:
            self.since.pop(name, None)
        else:
            self.since.setdefault(name, self.board.time)
        wants = bool(self.faults.get(name) != 'held' and name not in self.missing and needs(self))
        left = self.times.get('t_2v5' if name == 'PG_2V5' else name, 0.0) - (self.board.time - self.since.get(name, self.board.time)) * 1000 if commands else 0.0
        return self._go(name, wants, max(0.0, left), 0.0)

    def _go(self, name, wants, rise, fall):
        """-> True when the state has changed at once."""
        if wants == self.target[name]:
            return False
        self.target[name] = wants
        self.turn[name] += 1                        # whatever was planned before is void
        turn, wait = self.turn[name], rise if wants else fall
        if wait > 1e-9 and self.on[name] != wants:
            self.board.after(wait / 1000, lambda: self._arrive(name, turn, wants))
            return False
        return self._set(name, wants)

    def _arrive(self, name, turn, level):
        if self.turn[name] == turn:
            self._set(name, level)
            self.update()

    def _set(self, name, level):
        if self.on[name] == level:
            return False
        self.on[name] = level
        if name in ('I1', 'I2', 'I3', 'I4'):
            self.board.ready(name, int(level))
        return True


# --- the multimeter -------------------------------------------------------------------------------------------------

DIODE = (0.2, 0.4)              # V on "all ready" when a diode holds it down, at 0.33 mA
DIODE_1K = (0.35, 0.8)          # V on the lines of the chipset: 1 kOhm in series, 3 mA through the diode and the ready output
HELD = (0.0, 0.1)               # V on a ready line that its own chip holds down
SUPPLIES = tuple(NEEDS)
PULLED = {'I4': '3VA_DSW', 'I1': '3VSUS', 'PG_1V2': '3VSUS', 'PG_2V5': '3VSUS', 'PG_AUX': '3VSUS', 'I2': '3VS', 'I3': '3VS'}
CHIPSET = {'RSMRST': ('H3', ('I4', 'PG_AUX')), 'PWROK': ('H5', ('I3', 'I4')), 'SYSPWROK': ('H6', ('I4',))}      # behind the diodes


def meter(on, lines, nets, volts, unknown=(), pins=None, pulled=True):
    """-> {point: [lowest, highest] volts, or None = nobody can tell}. ``pins``: levels at the controller itself.

    ``nets``: for a ready line its level, and under NAME_end, NAME_wire, NAME_short what its own end says, all lines that are
    one conductor with it, and what holds it by force. Lines of one conductor are answered together: one wire, one voltage.
    """
    out = {}
    for name in SUPPLIES:
        v = volts.get(name)
        out[name] = None if name in unknown or on[name] and v is None else [v, v] if on[name] else [0.0, 0.0]
    for name, source in PULLED.items():
        level, short, wire = nets.get(name, int(on[name])), nets.get(name + '_short'), nets.get(name + '_wire', (name,))
        sources = [volts[PULLED[n]] for n in wire if _pulls(n, on, pulled)]
        if short in ('gnd', 'vcc'):
            out[name] = [0.0, 0.0] if short == 'gnd' else [3.3, 3.3]
        elif level and (len(sources) == len(wire) or short == 'one'):       # a signal made high needs no pull-up
            out[name] = [min(sources), max(sources)] if len(sources) == len(wire) else [3.3, 3.3]
        else:
            out[name] = _low(wire, on, lines, nets, sources)
    for name, (pin, diodes) in CHIPSET.items():
        driven = (lines.get(pin) or 0) == 1
        low = [d for d in diodes if not nets.get(d, int(on[d]))]
        out[name] = [0.0, 0.0] if not driven else list(DIODE_1K) if low else [3.3, 3.3]
    for name in ('E3', 'E5', 'E4', 'E2', 'E0', 'E1'):
        level = lines.get(name)
        out[name] = None if level is None else [3.3, 3.3] if level else [0.0, 0.0]
    return out


def _pulls(name, on, pulled):
    return on[PULLED[name]] and (name != 'I2' or pulled)


def _low(wire, on, lines, nets, sources):
    """Volts on a conductor that is not high. ``wire``: its lines, ``sources``: volts of its pull-ups that are alive."""
    if not sources:
        return [0.0, 0.0]                           # nothing pulls the line up: exactly zero, and that tells where to look
    if any(not nets.get(n + '_end', int(on[n])) for n in wire if n != 'I2'):
        return list(HELD)                           # a chip holds it by itself, harder than any diode
    if 'I2' in wire and [d for d in DIODES if d not in wire and not (lines.get('S3') if d == 'S3' else nets.get(d, int(on[d])))]:
        return list(DIODE)
    return list(HELD) if len(sources) == len(wire) else None        # one pull-up alive and one dead: something between
