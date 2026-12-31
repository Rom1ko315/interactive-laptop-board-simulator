"""A two-cell battery that charges and discharges. A simple model around numbers read from a real battery on the bus."""
import math

from ec_emulator.smbus import Device

CAPACITY, DESIGN = 4027, 4730           # mAh, both read from the battery
# Fitted to 25 readings of the board between 14 and 45 %: at rest, at -0.78 A and at +2..3.5 A.
# The largest error is 62 mV, the mean one 30 mV over the 25 readings in the table. Everything outside 14..45 % is assumed.
RESISTANCE = 0.1775                     # ohm
OPEN_CIRCUIT = ((0, 6.50), (5, 7.10), (14, 7.495), (30, 7.714), (45, 7.725), (60, 7.85), (80, 8.15), (100, 8.55))
WAKE_CURRENT, FULL_CURRENT, FULL_VOLTAGE = 0x0140, 0x0E3D, 0x2198
WAKE_SECONDS = 1.0                      # chosen so that 0E00 follows 0140 after 2-3 s; on the board it took 3.0-3.7 s


def open_circuit(level):
    """V without a current. Beyond 0 and 100 % the end pieces of the curve go on straight: a pack that was drained too deep or
    charged too far. Nobody measured that; it is there so that every voltage has its place."""
    for (a, low), (b, high) in zip(OPEN_CIRCUIT, OPEN_CIRCUIT[1:]):
        if level <= b:
            break
    return max(0.0, low + (high - low) * (level - a) / (b - a))


def level_of(volts):
    """The other way round: per cent for V without a current. It is exact, because the curve only rises."""
    for (a, low), (b, high) in zip(OPEN_CIRCUIT, OPEN_CIRCUIT[1:]):
        if volts <= high:
            break
    return a + (b - a) * (volts - low) / (high - low)


def slope(level):
    """mV for one per cent at this place of the curve."""
    return 1000 * next(((d - c) / (b - a) for (a, c), (b, d) in zip(OPEN_CIRCUIT, OPEN_CIRCUIT[1:]) if level <= b), 0.02)


# Where the electronics of a battery steps in. Usual values for such cells; for this battery they are assumed.
CELL_HIGH, CELL_HIGH_BACK, CELL_LOW, CELL_LOW_BACK = 4400, 4300, 2800, 3000     # mV
HOT, HOT_BACK, COLD, COLD_BACK = 60, 55, 0, 3                                   # degrees, for charging
# Bits of BatteryStatus, Smart Battery Data
OVER_CHARGED, TERMINATE_CHARGE, OVER_TEMP, TERMINATE_DISCHARGE, FULLY_DISCHARGED = 0x8000, 0x4000, 0x1000, 0x0800, 0x0010


def word(milliamps):
    """A signed 16-bit register: a number beyond its ends stops at the end and never changes its sign."""
    return max(-32768, min(32767, round(milliamps))) & 0xFFFF


class Battery:
    def __init__(self, cfg):
        self.guards = set()             # what the battery protects itself from now: high, low, hot, cold
        self.cfg = cfg
        self.level = float(cfg['charge']) + cfg['beyond']      # per cent, and what lies beyond the two ends
        self.current = 0.0              # mA that really flow now, + charging; the power path decides it, nobody else
        self.gauge = 0.0                # what the battery's own meter says: the same, but not at once
        self.average = 0.0
        self.full = self.charge >= 100
        self.asked = (0, 0)
        self.awake = 0.0                # seconds since it began to answer
        self.flowing = 0.0              # seconds of charging current
        self.device = Device({0x00: 0, 0x02: 0x00E4, 0x03: 0x6001, 0x0C: 1, 0x10: CAPACITY, 0x17: 20,
                              0x18: DESIGN, 0x19: 7850, 0x1A: 0x31, 0x1B: 0x5000, 0x1C: 0x1234, 0x22: b'OOI0', 0x23: b'\0\0',
                              0x3C: 0, 0x3D: 0})
        self.publish()

    @property
    def charge(self):
        """Per cent that are really in it."""
        return min(100.0, max(0.0, self.level))

    @charge.setter
    def charge(self, value):
        self.level = float(value)

    @property
    def percent(self):
        """Per cent that its electronics believe in: with the lock on they are wrong."""
        return self.cfg['percent'] if self.cfg['percent_manual'] else self.charge

    @property
    def connected(self):
        """Its two power wires. A battery that does not answer on the bus is still connected."""
        return self.cfg['battery'] != 'none'

    @property
    def emf(self):
        """V without a current. Volts chosen by a person are the volts at its wires, whatever flows."""
        if self.cfg['cells_manual']:
            return (self.cfg['cell1'] + self.cfg['cell2']) / 1000
        if self.cfg['volts_manual']:
            return self.cfg['volts'] / 1000
        return open_circuit(self.level)

    @property
    def ohm(self):
        return 0.0 if self.cfg['cells_manual'] or self.cfg['volts_manual'] else RESISTANCE

    def at(self, current):
        """mV at the wires while so many mA flow in."""
        return max(0.0, 1000 * self.emf + current * self.ohm)

    @property
    def millivolts(self):
        return round(self.at(self.current))

    @property
    def cells(self):
        if self.cfg['cells_manual']:
            return self.cfg['cell1'], self.cfg['cell2']
        return self.halves(self.millivolts)

    def halves(self, volts):
        """The two cells of so many mV. They differ by the skew, and together they are always the whole."""
        first = min(volts, max(0, (volts + self.cfg['skew']) // 2))
        return first, volts - first

    def feed(self, watts):
        """mA out of it for so many watts, or None: it cannot give them at any current."""
        volts, ohm = self.emf, self.ohm
        inside = volts * volts - 4 * ohm * watts
        if volts <= 0 or inside < 0:
            return None
        return 1000 * (2 * watts / (volts + math.sqrt(inside)))

    def most(self, watts):
        """The same, but as much as it can."""
        current = self.feed(watts)
        return current if current is not None else 1000 * self.emf / (2 * self.ohm) if self.ohm else 0.0

    def accepts(self, watts):
        """mA into it for so many watts."""
        volts, ohm = self.emf, self.ohm
        if volts + ohm <= 0:
            return math.inf
        return 1000 * 2 * watts / (volts + math.sqrt(volts * volts + 4 * ohm * watts))

    def takes(self, target):
        """mA the cells take when the charger holds ``target`` mV."""
        if self.cfg['smooth_locks'] and not self.ohm and abs(target - 1000 * self.emf) > 0.5:
            return math.inf if target > 1000 * self.emf else 0.0        # locked volts do not rise, so they never stand in the way
        if self.cfg['smooth_locks']:            # or they were locked just where the charger holds them: all goes on as it was
            return max(0.0, target - 1000 * open_circuit(self.level)) / RESISTANCE
        return max(0.0, target - 1000 * self.emf) / RESISTANCE

    def protect(self, release=False):
        """The battery looks after itself, with a gap between stepping in and letting go.

        Letting go is a step of its own, once at the beginning of a moment. A cell recovers as soon as the load is gone, and
        without this one moment would go round for ever: off, recovered, on, low, off. That step puts nothing on: the
        current is still the one of the last answer.
        """
        low, high, warm, now = min(self.cells), max(self.cells), self.cfg['battery_temp'], self.guards
        if not self.cfg['battery_guard']:
            now.clear()
            return
        for name, starts, ends in (('high', high >= CELL_HIGH, high <= CELL_HIGH_BACK), ('low', low <= CELL_LOW, low >= CELL_LOW_BACK),
                                   ('hot', warm >= HOT, warm <= HOT_BACK), ('cold', warm <= COLD, warm >= COLD_BACK)):
            if release and ends:
                now.discard(name)
            elif not release and starts:
                now.add(name)

    @property
    def gives(self):
        """Does it feed the laptop at all?"""
        return self.connected and self.charge > 0 and 'low' not in self.guards

    def flowed(self):
        """The power path has settled. Another direction or nothing at all: the meter does not remember the old current."""
        if self.gauge * self.current <= 0:
            self.gauge = self.current

    def tick(self, seconds, answering):
        """Time has gone by with the present current."""
        self.gauge += (self.current - self.gauge) * min(1.0, seconds / 0.4)
        self.average += (self.current - self.average) * seconds / 15
        # A pack beyond an end of the curve can only come back; nobody gets there by charging or running
        low, high = min(0.0, self.level), max(100.0, self.level)
        self.level = min(high, max(low, self.level + self.current * seconds / 36 / CAPACITY * self.cfg['battery_speed']))
        if self.charge >= 99.95 or self.charge > 97 and 0 < self.current < 200:
            self.full = True
        elif self.charge < 95:
            self.full = False
        self.awake = self.awake + seconds if answering else 0.0
        self.flowing = self.flowing + seconds if self.current > 0 and self.awake > 1.5 else 0.0

    @property
    def wishes(self):
        """mA and mV it would ask for by itself."""
        if self.guards & {'high', 'hot', 'cold'} or self.full or self.awake < 0.8:
            return 0, 0
        return FULL_CURRENT if self.flowing >= WAKE_SECONDS else WAKE_CURRENT, FULL_VOLTAGE

    def publish(self):
        cfg, r = self.cfg, self.device.registers
        self.protect()
        stops = self.guards & {'high', 'hot', 'cold'}
        self.asked = asked = (cfg['ask_current'], cfg['ask_voltage']) if cfg['ask_manual'] and not stops else self.wishes
        percent, volts = round(self.percent), self.millivolts
        remaining = round(CAPACITY * self.percent / 100)
        # 0040 it is not charging; 0100 less time is left than the number in cell 02 (Smart Battery Data, remaining time alarm)
        minutes = min(65535, round(remaining * 60 / -self.average)) if self.average < -50 else 65535
        state = 0x80 | (0x40 if self.gauge <= 0 else 0) | (0x100 if minutes < r[0x02] else 0)
        status = cfg['status'] if cfg['status_manual'] else state | (0x20 if self.full else 0) | (TERMINATE_CHARGE if stops else 0) \
            | (OVER_CHARGED if 'high' in stops else 0) | (OVER_TEMP if 'hot' in stops else 0) \
            | (TERMINATE_DISCHARGE | FULLY_DISCHARGED if 'low' in self.guards else 0)
        told = cfg['gauge'] if cfg['gauge_manual'] else self.gauge          # its own meter, not the shunts of the board
        first, second = self.cells
        r.update({0x08: round((cfg['battery_temp'] + 273.15) * 10), 0x09: volts, 0x0A: word(told),
                  0x0B: word(self.average), 0x0D: percent, 0x0E: math.ceil(100 * remaining / DESIGN), 0x0F: remaining, 0x11: minutes, 0x12: minutes, 0x14: asked[0], 0x15: asked[1],
                  0x16: status, 0x20: cfg['maker'].encode('ascii', 'replace'), 0x21: cfg['battery_name'].encode('ascii', 'replace'),
                  0x3F: first, 0x3E: second})
