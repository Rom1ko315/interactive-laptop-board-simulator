"""Lines between the controller and the board: cut them, short them, take a signal away, solder everything back.

A line:   pin --x(cut at the pin)-- [pull-up or pull-down] [short] --x(cut at the far end)-- the other end

Rules: a short to ground or to 3.3 V beats everything; then whoever drives the line; then the pull; without a pull the
line hangs in the air and its level is unknown. Nothing is invented for a hanging pin: it keeps the last level until a
person chooses 0, 1 or bouncing. The commands E0..E5 have their pulls from the boardview: E3, E4, E5 are pulled UP, so
with the pin of the controller cut off these supplies are always on; E0, E1 are pulled down; E2 has none and hangs.

A mode changes the signal itself, not the copper: absent, zero, one, late (ms), lost (seconds after start), dip (ms).
"""

# id: (direction seen from the controller, pull, active level)
LINES = {
    'B0': ('in', 1, 0), 'B1': ('in', 1, 0), 'B3': ('in', 1, 0), 'C6': ('in', 1, 0),
    'I1': ('in', 1, 1), 'I2': ('in', 1, 1), 'I3': ('in', 1, 1), 'I4': ('in', 1, 1),
    'E0': ('out', 0, 1), 'E3': ('out', 1, 1), 'E4': ('out', 1, 1), 'E5': ('out', 1, 1), 'H3': ('out', 0, 1), 'H6': ('out', 0, 1),
    'H4': ('out', 0, 1), 'H5': ('out', 0, 1), 'D1': ('out', 0, 1), 'E1': ('out', 0, 1), 'E2': ('out', None, 1),
    'B5': ('out', 1, 0), 'A0': ('out', 0, 1), 'A1': ('out', 1, 0), 'A2': ('out', 1, 0), 'H7': ('out', 0, 1),
    'SDA': ('bus', 1, None), 'SCL': ('bus', 1, None),
    'SDA_charger': ('branch', None, None), 'SCL_charger': ('branch', None, None), 'SDA_battery': ('branch', None, None),
    'SCL_battery': ('branch', None, None), 'SDA_sensor': ('branch', None, None), 'SCL_sensor': ('branch', None, None),
    'ADC': ('adc', None, None), 'R_TOP': ('part', None, None), 'R_BOTTOM': ('part', None, None),
}
LINES.update({f'KSO{i}': ('matrix', None, None) for i in range(16)})
LINES.update({f'KSI{i}': ('matrix', None, None) for i in range(8)})
NEIGHBOURS = {'SDA': 'SCL', 'SCL': 'SDA', 'I1': 'I2', 'I2': 'I3', 'I3': 'I2',
              **{f'KSO{i}': f'KSO{i + 1 if i < 15 else 14}' for i in range(16)}, **{f'KSI{i}': f'KSI{i + 1 if i < 7 else 6}' for i in range(8)}}
ENABLES = ('E0', 'E1', 'E2', 'E3', 'E4', 'E5')       # cut at the far end: the pull stays with the controller, the converter sees nothing
WHOLE = dict(cut=None, short=None, hang=None, mode=None, value=None)
CUTS, SHORTS, HANGS = (None, 'pin', 'far'), (None, 'gnd', 'vcc', 'next'), (None, 0, 1, 'bounce')
MODES = {None: None, 'absent': None, 'zero': None, 'one': None, 'late': 500, 'lost': 5, 'dip': 100}


def allowed(line, state):
    """What can be done to a line at all."""
    cut, short, hang, mode = (state[k] for k in ('cut', 'short', 'hang', 'mode'))
    if line not in LINES or cut not in CUTS or short not in SHORTS or hang not in HANGS or mode not in MODES:
        return False
    kind = LINES[line][0]
    if mode and kind not in ('in', 'out'):
        return False
    if kind == 'part':
        return not short and not hang and cut != 'far'
    if kind == 'branch':
        return not short and not hang
    if kind == 'matrix':
        return short != 'vcc' and hang is None
    return short != 'next' or line in NEIGHBOURS


class Wiring:
    def __init__(self):
        self.broken = {}                # line -> its state, only the changed ones

    def set(self, line, **state):
        state = {**WHOLE, **state}
        if not allowed(line, state):
            return False
        if state['mode'] and MODES[state['mode']] is not None:
            try:
                state['value'] = min(60000.0, max(0.0, float(MODES[state['mode']] if state['value'] is None else state['value'])))
            except (TypeError, ValueError):
                return False
        else:
            state['value'] = None
        if state == WHOLE:
            self.broken.pop(line, None)
        else:
            self.broken[line] = state
        return True

    def get(self, line):
        return self.broken.get(line, WHOLE)

    def signal(self, line, level, since, now, dipped):
        """What the driving end gives. ``since``: when it took this level; ``dipped``: end of the dip, model seconds."""
        w = self.get(line)
        mode, active = w['mode'], LINES[line][2]
        if not mode or level is None:
            return level
        if mode in ('zero', 'one'):
            return int(mode == 'one')
        gone = (mode == 'absent' or mode == 'late' and now < since + w['value'] / 1000 - 1e-6
                or mode == 'lost' and now >= w['value'] - 1e-6 or mode == 'dip' and now < dipped - 1e-6)
        return 1 - active if level == active and gone else level

    def middle(self, line, driven):
        """Level between the two cuts -> 0, 1 or None when it hangs. ``driven``: level of the driving end or None."""
        w = self.get(line)
        if w['short'] in ('gnd', 'vcc'):
            return int(w['short'] == 'vcc')
        return driven if driven is not None else LINES[line][1]

    def at_pin(self, line, source):
        """What an input pin reads when the far end drives ``source``. None = hangs in the air."""
        w = self.get(line)
        return None if w['cut'] == 'pin' else self.middle(line, None if w['cut'] == 'far' else source)

    def at_far(self, line, latch):
        """What the board receives when the output pin drives ``latch``. None = hangs and nobody has chosen."""
        w = self.get(line)
        if w['cut'] == 'far':
            level = 0 if line in ENABLES else LINES[line][1]
        else:
            level = self.middle(line, None if w['cut'] == 'pin' else latch)
        return level if level is not None else w['hang'] if w['hang'] in (0, 1) else None

    def fight(self, line, latch):
        """An output pin drives against a short: on a real board this can burn the pin."""
        w = self.get(line)
        return LINES[line][0] == 'out' and w['cut'] != 'pin' and w['short'] in ('gnd', 'vcc') and latch != int(w['short'] == 'vcc')

    def joined(self, line):
        """Other lines soldered to this one, both reachable from the pins."""
        return [o for o in NEIGHBOURS if o != line and (self.get(line)['short'] == 'next' and NEIGHBOURS.get(line) == o
                                                        or self.get(o)['short'] == 'next' and NEIGHBOURS[o] == line)]

    def group(self, line):
        """The line and everything soldered to it, however long the chain: one conductor."""
        found, queue = {line}, [line]
        while queue:
            for other in self.joined(queue.pop()):
                if other not in found:
                    found.add(other)
                    queue.append(other)
        return found

    def level(self, line, given):
        """The middle of a line, between its two cuts: one level for the whole conductor. ``given(line)``: its far end.

        Ground beats a hard 3.3 V, both beat the ends, a low open-drain end beats the pull. None = nothing holds it.
        """
        group = self.group(line)
        shorts = {self.get(o)['short'] for o in group}
        if 'gnd' in shorts:
            return 0
        if 'vcc' in shorts:
            return 1
        ends = [given(o) for o in group if self.get(o)['cut'] != 'far']
        if 0 in ends:
            return 0
        return 1 if 1 in ends or any(LINES[o][1] for o in group) else None

    # --- the bus -----------------------------------------------------------------------------------

    def bus(self):
        """-> (what the controller meets: 'ok', 'nobody', 'sda_low', 'scl_low', 'joined', 'no_clock'; levels SCL, SDA)."""
        levels = {}
        for line in ('SCL', 'SDA'):
            w = self.get(line)
            level = None if w['cut'] == 'pin' else self.middle(line, None)
            levels[line] = level if level is not None else w['hang'] if w['hang'] in (0, 1) else 1
        sda, scl = self.get('SDA'), self.get('SCL')
        cuts = (sda['cut'], scl['cut'])
        if not levels['SCL']:
            state = 'scl_low'
        elif not levels['SDA']:
            state = 'sda_low'
        elif scl['short'] == 'vcc' and scl['cut'] != 'pin':
            state = 'no_clock'
        elif 'next' in (sda['short'], scl['short']) and 'pin' not in cuts:
            state = 'joined'
        elif any(cuts) or sda['short'] == 'vcc':
            state = 'nobody'
        else:
            state = 'ok'
        return state, levels['SCL'], levels['SDA']

    def reaches(self, device):
        return not any(f'{line}_{device}' in self.broken for line in ('SDA', 'SCL'))

    # --- the keyboard matrix ---------------------------------------------------------------------------

    def matrix(self, pressed):
        """Pressed places -> places the controller sees. Rows and columns that are joined act as one."""
        if not any(k.startswith('KS') for k in self.broken):
            return set(pressed)
        cut = {line for line, w in self.broken.items() if w['cut']}
        grounded = {line for line, w in self.broken.items() if w['short'] == 'gnd'}

        def together(line):
            found, queue = {line}, [line]
            while queue:
                for other in self.joined(queue.pop()):
                    if other not in found:
                        found.add(other)
                        queue.append(other)
            return found
        seen = set()
        for column, row in pressed:
            columns, rows = together(f'KSO{column}'), together(f'KSI{row}')
            if columns & grounded:              # a grounded column pulls its keys down whichever column is being asked
                columns = columns | {f'KSO{i}' for i in range(16)}
            seen |= {(int(c[3:]), int(r[3:])) for c in columns - cut for r in rows - cut}
        for i in range(8):
            if together(f'KSI{i}') & grounded and f'KSI{i}' not in cut:
                seen |= {(c, i) for c in range(16)}
        return seen
