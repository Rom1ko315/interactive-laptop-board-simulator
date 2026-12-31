"""Values on the page that pull each other, and the locks that stop them.

There are three kinds of rows, and they answer a hand differently:
    states          charge, volts, cells, loads, adapter, shunts: they stay where they were put, the others follow
    consequences    the current of the charger, the wishes of the battery, the temperature of the processor: somebody else
                    decides them every moment, so a hand can only hold them, and the lock closes by itself
    meters          both shunt sensors and the meter of the battery: a hand makes them lie, the lock closes by itself
A closed lock keeps the number whatever the rest says; ``free`` is what stood there without it. Closing a lock moves nothing.
Everything is worked out here from the state of the Sim, so a saved run, a rewind and a link give the same answers.
"""
import copy
import math
from collections import ChainMap

from .battery import level_of, slope
from .power import WATCHDOG

LOCKS = {'charge': 'percent_manual', 'volts': 'volts_manual', 'cell1': 'cells_manual', 'cell2': 'cells_manual',
         'ask_current': 'ask_manual', 'ask_voltage': 'ask_manual', 'charge_current': 'charge_manual', 'shunt_in': 'shunt_in_manual',
         'shunt_bat': 'shunt_bat_manual', 'gauge': 'gauge_manual', 'cpu_temp': 'heat_from_load'}
OPEN = {'heat_from_load': True}                 # the only flag that means an open lock; every other one closes it
SENSORS = {'shunt_in': 'shunt_in_r', 'shunt_bat': 'shunt_bat_r'}
CELLS = ('cell1', 'cell2')
# name: (low, high, whole numbers only). A sensor is moved in the numbers of the chip, which believes in 10 milliohm
MOVES = {'source_volts': (0, 30, False), 'source_watts': (0, 300, False), 'cpu_watts': (0, 150, False), 'rest_watts': (0, 100, False),
         'cpu_temp': (0, 130, True), 'charge': (0, 100, False), 'volts': (0, 20000, False), 'cell1': (0, 5000, False), 'cell2': (0, 5000, False),
         'battery_temp': (-20, 90, True), 'ask_current': (0, 0xFFFF, True), 'ask_voltage': (0, 0xFFFF, True), 'charge_current': (0, 10000, True),
         'shunt_in': (0, 20000, False), 'shunt_bat': (-20000, 20000, False), 'gauge': (-20000, 20000, True),
         'shunt_in_r': (1, 100, False), 'shunt_bat_r': (1, 100, False)}
NEARLY = 0.5                    # mV: closer than this two voltages look the same on the page
GESTURE = 250                   # ticks: a slider that comes back within so long comes back to the same place
JUST_ABOVE, JUST_BELOW = 0.001, 99.999          # per cent: the two ends of a pack that works
FLAT = 3.0                      # mV for one per cent: where the curve is flatter, volts say little about the charge
THROTTLE = 100                  # degrees: here the processor slows itself down, by itself
SEEN = {'charge': 0.1, 'cpu_temp': 1.0}         # so much must a row move to be noticed; the others 2 mV or mA


def closed(cfg, name):
    flag = LOCKS.get(name)
    if name == 'volts' and cfg['cells_manual']:
        return False                            # locked cells decide it, whatever its own lock says
    return flag is not None and cfg[flag] != OPEN.get(flag, False)


# --- volts and charge ---------------------------------------------------------------------------------------------------

def volts_at(sim, level):
    """mV at the wires of the battery if so many per cent were in it now, with the current that would flow then. No locks here."""
    battery = copy.copy(sim.battery)
    battery.cfg = ChainMap(dict(volts_manual=False, cells_manual=False), sim.cfg)
    battery.guards, battery.level, battery.full = set(sim.battery.guards), level, level >= 100
    battery.protect(release=True)
    for _ in range(3):
        now = set(battery.guards)
        battery.current = sim.power.solve(sim.now, sim.consumption, battery, sim.charger.registers).battery
        battery.protect()
        if now == battery.guards:
            break
    return battery.at(battery.current)


def level_for(sim, volts):
    """Per cent at which the battery shows ``volts`` mV. Under a current there is no formula, so the place is found by halving.

    While the charger holds its voltage many charges show the same volts: then the lowest of them is taken, and more volts
    than the charger holds belong only to a pack that is overfull. A pack without charge feeds nobody, so it has its own piece.
    """
    volts -= 1e-6                               # the charger holds its volts up to the last digits of a float
    if volts < volts_at(sim, JUST_ABOVE):
        low, high = level_of(0.0), 0.0
    elif volts <= volts_at(sim, JUST_BELOW):
        low, high = JUST_ABOVE, JUST_BELOW
    else:
        low, high = 100.0, level_of(volts / 1000 + 5.0)
    for _ in range(50):
        middle = (low + high) / 2
        if volts_at(sim, middle) < volts:
            low = middle
        else:
            high = middle
    return high


def _charged(level):
    charge = min(100.0, max(0.0, level))
    return dict(charge=charge, beyond=level - charge)


def _to_volts(sim, name, volts):
    """-> values that bring the battery to ``volts``. A slider that returns within one gesture finds the very charge it left."""
    now, start = sim.battery.level, sim.gesture
    if not start or start[0] != name or sim.ticks > start[2] + GESTURE:
        start = (name, now, sim.ticks)
    sim.gesture = (name, start[1], sim.ticks)
    same = next((level for level in (now, start[1]) if abs(volts_at(sim, level) - volts) <= NEARLY), None)
    return _charged(level_for(sim, volts) if same is None else same)


# --- a hand ---------------------------------------------------------------------------------------------------------------

def moved(sim, name, value):
    """-> the options that change when a person drags this row to ``value``."""
    cfg, battery = sim.cfg, sim.battery
    if name == 'charge':
        return dict(percent=value) if closed(cfg, name) else dict(charge=value, beyond=0.0)
    if name == 'volts':
        if cfg['cells_manual']:
            return {}                           # it is the sum of two cells that are both locked
        return dict(volts=round(value)) if cfg['volts_manual'] else _to_volts(sim, name, value)
    if name in CELLS:
        if cfg['cells_manual']:
            return {name: round(value)}
        whole, other = battery.millivolts, battery.cells[name == 'cell1']
        if cfg['volts_manual']:                 # their sum is locked: what one takes the other gives
            value = min(value, whole)
            other = whole - value
        skew = round(value - other) * (1 if name == 'cell1' else -1)
        skew = skew if abs(skew) > 1 else 0     # an odd millivolt is not a difference
        return dict(skew=skew) if cfg['volts_manual'] else dict(_to_volts(sim, name, value + other), skew=skew)
    if name == 'cpu_temp':
        return dict(cpu_temp=value, heat_from_load=False)
    if name in SENSORS:
        return {name: value * 10 / cfg[SENSORS[name]], LOCKS[name]: True}
    if name in ('ask_current', 'ask_voltage'):  # the other one: as this battery asks when it is well
        other = {'ask_current': 'ask_voltage', 'ask_voltage': 'ask_current'}[name]
        return {name: value, 'ask_manual': True, **({} if cfg['ask_manual'] else {other: sim.defaults[other]})}
    if name in LOCKS:
        return {name: value, LOCKS[name]: True}
    out = {name: value}
    if name == 'source_watts':
        out['source_manual'] = True
    for sensor, ohms in SENSORS.items():        # a locked sensor goes on showing the chip the same number
        if name == ohms and closed(cfg, sensor):
            out[sensor] = cfg[sensor] * cfg[ohms] / value
    return out


def locked(sim, name, on):
    """-> the options that change when the lock of this row is turned. Closing it keeps the number that stands there now."""
    cfg, battery, power, flag = sim.cfg, sim.battery, sim.power, LOCKS[name]
    if not on:
        return {flag: OPEN.get(flag, False)}
    if closed(cfg, name) or name == 'volts' and cfg['cells_manual']:
        return {}
    now = {'percent_manual': lambda: dict(percent=round(battery.charge, 2)), 'volts_manual': lambda: dict(volts=battery.millivolts),
           'cells_manual': lambda: dict(zip(CELLS, battery.cells), volts_manual=False), 'ask_manual': lambda: dict(zip(('ask_current', 'ask_voltage'), battery.asked)),
           'charge_manual': lambda: dict(charge_current=max(0, round(battery.current))), 'shunt_in_manual': lambda: dict(shunt_in=power.flow.input),
           'shunt_bat_manual': lambda: dict(shunt_bat=power.flow.battery), 'gauge_manual': lambda: dict(gauge=round(battery.gauge)),
           'heat_from_load': lambda: dict(cpu_temp=sim.cpu_degrees)}[flag]()
    return {**now, flag: not OPEN.get(flag, False)}


# --- what stands there ----------------------------------------------------------------------------------------------------

def _signed(word):
    return word - 65536 if word > 32767 else word


def _free(sim, name):
    """What a locked row would show without its lock."""
    cfg, battery, power = sim.cfg, sim.battery, sim.power
    if name == 'charge':
        return battery.charge
    if name in ('volts', *CELLS):
        volts = round(volts_at(sim, battery.level))
        return volts if name == 'volts' else battery.halves(volts)[name == 'cell2']
    if name in ('ask_current', 'ask_voltage'):
        return battery.wishes[name == 'ask_voltage']
    if name == 'charge_current':
        alone = copy.copy(power)
        alone.cfg = ChainMap(dict(charge_manual=False), cfg)
        return max(0.0, alone.solve(sim.now, sim.consumption, battery, sim.charger.registers).battery)
    return {'shunt_in': power.flow.input * cfg['shunt_in_r'] / 10, 'shunt_bat': power.flow.battery * cfg['shunt_bat_r'] / 10,
            'gauge': battery.gauge, 'cpu_temp': sim.heat_goal}[name]


def _shown(sim, name):
    cfg, battery, power = sim.cfg, sim.battery, sim.power
    if name == 'source_watts':
        return cfg[name] if cfg['source_manual'] else None
    if name in SENSORS:
        return (power.sensed_input if name == 'shunt_in' else power.sensed_battery) * cfg[SENSORS[name]] / 10
    live = {'charge': lambda: battery.percent, 'volts': lambda: battery.millivolts, 'cell1': lambda: battery.cells[0], 'cell2': lambda: battery.cells[1],
            'ask_current': lambda: battery.asked[0], 'ask_voltage': lambda: battery.asked[1], 'cpu_temp': lambda: sim.cpu_degrees,
            'charge_current': lambda: cfg[name] if cfg['charge_manual'] else max(0.0, battery.current), 'gauge': lambda: _signed(battery.device.registers[0x0A])}
    return live[name]() if name in live else cfg[name]


def why_no_charge(sim):
    """The first thing that stops the current of the charger, as a code; None: nothing does."""
    r, battery, power = sim.charger.registers, sim.battery, sim.power
    limit = WATCHDOG[r.get(0x12, 0) >> 13 & 3]
    for code, stops in (('no_battery', not battery.connected), ('no_adapter', not power.open), ('ilim', power.ilim() <= 0), ('full', battery.full),
                        ('forbidden', r.get(0x12, 1) & 1), ('no_order', not (r.get(0x14) and r.get(0x15))), ('watchdog', limit is not None and sim.now - power.kicked >= limit)):
        if stops:
            return code
    return None


def _notes(sim):
    """Where a hand has met the edge of physics: row -> [code, number]. The words are in the strings.

    The word about the battery stands under the row that the hand holds, so that nothing else jumps while it is dragged.
    """
    cfg, battery, out = sim.cfg, sim.battery, {}
    hand = sim.pulled and sim.pulled['by']
    place, ours = (hand, True) if hand in ('volts', *CELLS) else ('volts', False)
    hold = sim.charger.registers.get(0x15, 0)
    if cfg['cells_manual']:
        out['volts'] = ['sum', None]
    elif cfg['volts_manual']:
        pass                                    # nobody asks the curve
    elif not 0 <= battery.level <= 100:
        out[place] = ['below' if battery.level < 0 else 'above', None]
    elif ours and sim.charging and not cfg['charge_manual'] and battery.millivolts >= hold - 1:
        out[place] = ['held', hold]
    elif ours and slope(battery.level) < FLAT:
        out[place] = ['flat', round(10 / slope(battery.level))]
    if not cfg['heat_from_load']:
        if cfg['cpu_temp'] >= THROTTLE:
            out['cpu_temp'] = ['too_hot', None]
    elif sim.cpu_draw < cfg['cpu_watts']:
        out['cpu_temp'] = ['throttle', round(sim.cpu_draw, 1)]
    if cfg['charge_manual'] and cfg['charge_current'] and not sim.charging:
        out['charge_current'] = ['stopped_' + (why_no_charge(sim) or 'other'), None]
    return out


def picture(sim):
    """For the page: row -> [number, is it locked, what it would be without the lock], notes, and who was pulled last."""
    rows = {name: [_shown(sim, name), closed(sim.cfg, name), _free(sim, name) if closed(sim.cfg, name) else None] for name in MOVES}
    return dict(rows={name: [round(x, 2) if isinstance(x, float) and math.isfinite(x) else x for x in row] for name, row in rows.items()},
                notes=_notes(sim), pulled=sim.pulled)


def aims(sim):
    """Where every row stands or is going to. Slow ones count by their goal: they will be there without another push."""
    out = {name: _shown(sim, name) for name in MOVES}
    if not closed(sim.cfg, 'cpu_temp'):
        out['cpu_temp'] = sim.heat_goal
    if not closed(sim.cfg, 'gauge'):
        out['gauge'] = sim.battery.current
    if not closed(sim.cfg, 'ask_current'):
        out['ask_current'], out['ask_voltage'] = sim.battery.wishes
    return out


def followed(before, after):
    """Rows that have moved between two moments."""
    return [name for name in MOVES if before[name] is not None and after[name] is not None and abs(after[name] - before[name]) >= SEEN.get(name, 2)]
