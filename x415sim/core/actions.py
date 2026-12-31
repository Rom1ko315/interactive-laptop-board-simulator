"""The one gate for everything a person, a file or a link asks for.

``normalise`` looks at the whole action before anything is changed: only known fields, only the right types, finite
numbers inside their range, plain text. What comes out is safe to carry out, to write down and to send to somebody.
"""
import math

from .keyboard import LAYOUTS
from .links import LOCKS, MOVES
from .power import FAULTS as INPUT_FAULTS
from .rails import FAULTS
from .scenarios import SCENARIOS
from .wiring import MODES, WHOLE, allowed

# name: (default, kind, limits). The whole state a person can choose, so it can be saved and sent to somebody.
OPTIONS = {
    'adapter': (True, bool, None),
    'r_top': (100.0, float, (1, 1000)), 'r_bottom': (56.0, float, (0.1, 2000)),
    'battery': ('ok', str, ('ok', 'none', 'silent')),
    'charge': (30.0, float, (0, 100)),
    'beyond': (0.0, float, (-60, 1000)), 'skew': (0, int, (-5000, 5000)),       # per cent past the end of the curve; mV, first cell minus second
    'percent_manual': (False, bool, None), 'percent': (30.0, float, (0, 100)),
    'smooth_locks': (False, bool, None),        # locks of links.py: closing one moves nothing. Runs saved before them have the old, rougher ones
    'volts_manual': (False, bool, None), 'volts': (7700, int, (0, 20000)),
    'ask_manual': (False, bool, None), 'ask_current': (0x0E3D, int, (0, 0xFFFF)), 'ask_voltage': (0x2198, int, (0, 0xFFFF)),
    'status_manual': (False, bool, None), 'status': (0x0080, int, (0, 0xFFFF)),
    'battery_temp': (25, int, (-20, 90)), 'maker': ('ASUSTEd3AA', str, 16), 'battery_name': ('SIM-415', str, 16),
    'battery_speed': (1, int, (0, 2000)), 'cpu_watts': (7.0, float, (0, 150)), 'rest_watts': (5.0, float, (0, 100)),
    'cells_manual': (False, bool, None), 'cell1': (3850, int, (0, 5000)), 'cell2': (3850, int, (0, 5000)),
    'battery_guard': (True, bool, None),
    'source_volts': (19.0, float, (0, 30)), 'source_manual': (False, bool, None), 'source_watts': (45.0, float, (0, 300)),
    'input_fault': ('none', str, INPUT_FAULTS), 'shunt_in_r': (10.0, float, (1, 100)), 'shunt_bat_r': (10.0, float, (1, 100)),
    'charge_manual': (False, bool, None), 'charge_current': (1000, int, (0, 10000)),
    'shunt_in_manual': (False, bool, None), 'shunt_in': (1000.0, float, (0, 200000)),
    'shunt_bat_manual': (False, bool, None), 'shunt_bat': (0.0, float, (-200000, 200000)),
    'gauge_manual': (False, bool, None), 'gauge': (0, int, (-20000, 20000)),
    'charger_silent': (False, bool, None),
    'board_sensor': (True, bool, None), 'board_temp': (42, int, (0, 127)), 'thermal_out': ('ok', str, ('ok', 'stuck', 'open')),
    'thermistors': (False, bool, None), 'thermistor_code': (0x80, int, (0, 255)),
    'no_I1': (False, bool, None), 'no_I2': (False, bool, None), 'no_I3': (False, bool, None), 'no_I4': (False, bool, None),
    'delay_I1': (8.0, float, (0, 20000)), 'delay_I2': (0.7, float, (0, 20000)), 'delay_I3': (1.6, float, (0, 20000)), 'delay_I4': (1.5, float, (0, 20000)),
    'chipset_silent': (False, bool, None), 'autostart': (True, bool, None),
    'computer': ('windows', str, ('none', 'bios', 'windows')),
    'acpi': (True, bool, None),
    'lid': (False, bool, None), 'keyboard': ('14', str, ('14', '15')), 'cpu_temp': (52, int, (0, 125)), 'heat_from_load': (True, bool, None), 'cpu_silent': (False, bool, None),
    'finger_on_fan': (False, bool, None),
}
DEFAULTS = {name: option[0] for name, option in OPTIONS.items()}
BEFORE = {'autostart': False, 'heat_from_load': False}      # these defaults were others once: a run that does not name them means the old ones
DEVICES = {0x09: 'charger', 0x0B: 'battery', 0x48: 'sensor', 0x3F: 'therm'}
RAW = ('bus', 'host', 'pins', 'interrupts', 'registers')
RAM = (0x80000, 0x90000)
RECORDED = ('set', 'move', 'lock', 'power', 'key', 'os', 'type', 'repower', 'poke', 'wire', 'answer', 'fault', 'lost')       # what a saved run may contain
MAX_ACTIONS = 20_000            # in one saved run; a long poke counts for more, see ``weight``


class BadAction(Exception):
    """args: code of the message in the strings, then what it is about."""


def number(name, value, low, high, whole=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BadAction('number', name)
    if isinstance(value, float) and not math.isfinite(value) or not low <= value <= high:
        raise BadAction('range', f'{name}: {low}…{high}')
    if whole:
        if value != int(value):
            raise BadAction('whole', name)
        return int(value)
    return float(value)


def flag(name, value):
    if not isinstance(value, bool):
        raise BadAction('flag', name)
    return value


def one_of(name, value, allowed_values):
    if not isinstance(value, str) or value not in allowed_values:
        raise BadAction('choice', name)
    return value


def text(name, value, longest):
    if not isinstance(value, str) or len(value) > longest or any(not 32 <= ord(c) < 127 for c in value):
        raise BadAction('text', f'{name}, {longest}')
    return value


def table(name, value):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise BadAction('fields', name)
    return value


def option(name, value):
    if name not in OPTIONS:
        raise BadAction('option', printable(name))
    _, kind, limits = OPTIONS[name]
    if kind is bool:
        return flag(name, value)
    if kind is str:
        return one_of(name, value, limits) if isinstance(limits, tuple) else text(name, value, limits)
    return number(name, value, *limits, whole=kind is int)


def options(values):
    values = dict(table('values', values))
    if 'load' in values:                        # runs saved before the load was split into the processor and the rest
        load = number('load', values.pop('load'), 0, 250)
        cpu = min(150.0, max(0.0, load - 5.0))
        values = {'rest_watts': load - cpu, 'cpu_watts': cpu, **values}
    return {name: option(name, value) for name, value in values.items()}


def printable(value):
    return ''.join(c if 32 <= ord(c) < 0xD800 else '?' for c in str(value)[:40])


def address(value, size, ram=True):
    if isinstance(value, str):
        try:
            value = int(value, 16) if len(value) <= 8 else -1
        except ValueError:
            raise BadAction('address', printable(value)) from None
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value < size or ram and RAM[0] <= value < RAM[1]):
        raise BadAction('address', printable(value))
    return value


def normalise(action, size=0, keyboard='14'):
    """-> a new dict with the known fields only. ``size``: of the image; ``keyboard``: which one is in place now."""
    if not isinstance(action, dict) or not isinstance(action.get('do'), str) or action['do'] not in RULES:
        raise BadAction('action', printable(action.get('do')) if isinstance(action, dict) else '')
    return dict(do=action['do'], **RULES[action['do']](action, size, keyboard))


def _set(a, size, keyboard):
    return dict(values=options(a.get('values')))


def _move(a, size, keyboard):
    name = one_of('name', a.get('name'), MOVES)
    low, high, whole = MOVES[name]
    return dict(name=name, value=number(name, a.get('value'), low, high, whole))


def _lock(a, size, keyboard):
    return dict(name=one_of('name', a.get('name'), LOCKS), on=flag('on', a.get('on', True)))


def _power(a, size, keyboard):
    if 'seconds' in a:
        return dict(seconds=number('seconds', a['seconds'], 0, 90))
    return dict(down=flag('down', a.get('down', False)))


def _key(a, size, keyboard):
    out = dict(name=one_of('name', a.get('name'), LAYOUTS[keyboard]))
    return dict(out, down=flag('down', a['down'])) if 'down' in a else out


def _poke(a, size, keyboard):
    if 'undo' in a:
        return dict(undo='all' if a['undo'] == 'all' else address(a['undo'], size, ram=False))
    values = a.get('bytes')
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 256:
        raise BadAction('bytes', '')
    start = address(a.get('address'), size)
    end = start + len(values)
    if start < size < end or start >= RAM[0] and end > RAM[1]:
        raise BadAction('address', f'{start:05X}')
    return dict(address=start, bytes=[number('bytes', v, 0, 255, True) for v in values])


def _wire(a, size, keyboard):
    if 'mend' in a:
        return dict(mend=one_of('mend', a['mend'], ('all',)))
    state = {k: a.get(k) for k in WHOLE}
    line = a.get('line')
    if not isinstance(line, str) or any(isinstance(v, (list, dict, bool)) for v in state.values()) or not allowed(line, state):
        raise BadAction('wire', printable(line))
    mode = state['mode']
    if mode and MODES[mode] is not None:
        state['value'] = number('value', MODES[mode] if state['value'] is None else state['value'], 0, 60000)
    else:
        state['value'] = None
    return dict(line=line, **{k: v for k, v in state.items() if v is not None})


def _fault(a, size, keyboard):
    part = one_of('part', a.get('part'), FAULTS)
    return dict(part=part, kind=None if a.get('kind') is None else one_of('kind', a['kind'], FAULTS[part]))


def _answer(a, size, keyboard):
    chosen = {}
    for register, value in table('set', a.get('set')).items():
        try:
            key = int(register, 16) if isinstance(register, str) and len(register) <= 2 else -1
        except ValueError:
            key = -1
        if key < 0:
            raise BadAction('address', printable(register))
        chosen[f'{key:02X}'] = number('set', value, 0, 0xFFFF, True)
    delay = a.get('delay')
    return dict(device=one_of('device', a.get('device'), DEVICES.values()), delay=number('delay', 0 if delay is None else delay, 0, 1000), set=chosen)


def _raw(a, size, keyboard):
    streams = a.get('streams') or []
    if not isinstance(streams, (list, tuple)):
        raise BadAction('fields', 'streams')
    return dict(streams=[one_of('streams', s, RAW) for s in streams], clear=flag('clear', a.get('clear', False)))


def _replay(a, size, keyboard):
    """The whole file is read before the present run is touched."""
    start = {**DEFAULTS, **BEFORE, **options(a.get('options'))}
    items = a.get('actions', [])
    if not isinstance(items, (list, tuple)) or len(items) > MAX_ACTIONS + 1:        # and the mark that the rest is lost
        raise BadAction('replay', str(MAX_ACTIONS))
    steps, board, last = [], start['keyboard'], 0
    for item in items:
        if not isinstance(item, (list, tuple)) or len(item) != 2 or not isinstance(item[1], dict) or item[1].get('do') not in RECORDED:
            raise BadAction('replay', str(len(steps) + 1))
        tick = number('tick', item[0], last, 10_000_000, True)      # in the order they happened
        step = normalise(item[1], size, board)
        if step['do'] == 'set':
            board = step['values'].get('keyboard', board)
        steps.append([tick, step])
        last = tick
    if not flag('complete', a.get('complete', True)) and not any(step['do'] == 'lost' for _, step in steps):
        steps.append([last, dict(do='lost')])   # saved before the mark existed: it breaks off after its last action
    return dict(options=start, actions=steps)


def _breakpoint(a, size, keyboard):
    value = a.get('address')
    if value is None or value == '':
        return dict(address=None)
    value = address(value, size, ram=False)
    if value & 1:
        raise BadAction('address', f'{value:05X}')
    return dict(address=value)


RULES = {
    'set': _set, 'move': _move, 'lock': _lock, 'power': _power, 'key': _key, 'poke': _poke, 'wire': _wire, 'fault': _fault, 'answer': _answer, 'raw': _raw, 'replay': _replay,
    'breakpoint': _breakpoint,
    'reset': lambda a, *_: dict(values=options(a.get('values'))),
    'os': lambda a, *_: dict(what=one_of('what', a.get('what'), ('shutdown', 'reboot', 'sleep', 'wake'))),
    'scenario': lambda a, *_: dict(id=one_of('id', a.get('id'), SCENARIOS)),
    'rewind': lambda a, *_: dict(seconds=number('seconds', a.get('seconds', 5), 0, 1e6)),
    'speed': lambda a, *_: dict(value=number('value', a.get('value', 1), 0.02, 1000)),
    'pause': lambda a, *_: dict(on=flag('on', a.get('on', True))),
    'journal': lambda a, *_: dict(on=flag('on', a.get('on', True))),
    'step': lambda a, *_: dict(until=None if a.get('until') is None else one_of('until', a['until'], ('access',))),
    'type': lambda *_: {}, 'lost': lambda *_: {}, 'repower': lambda *_: {}, 'restart': lambda *_: {},
}


def weight(action):
    return 1 + len(action.get('bytes') or ()) // 16
