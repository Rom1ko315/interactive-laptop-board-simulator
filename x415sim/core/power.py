"""The way of the power: adapter -> first shunt -> laptop and charger -> second shunt -> battery. A model, not firmware.

One answer for one moment: ``update`` moves the switches, ``solve`` finds the voltages and currents that go with them and
with the load, and everything shown anywhere (pins, shunts, registers, the page) is read from that one ``Flow``. When the
sources cannot carry the load there is no answer: the bus collapses and whoever lives on it goes out.
A switch is decided by what does not depend on the current that follows from it: by voltages without a load and by what
the switch remembers. So asking twice gives the same answer. If it ever does not, ``steady`` is False and no number is promised.
The chip follows the public data sheet of the BQ24780S: when it takes an adapter and after which wait, what closes the
input for good, how it gives up charging at the limit in 3F, when the battery may help, when it calls PROCHOT.
Average currents only: no ripple and no switching. Numbers of the board come from ``values``. On the way to the bus a
part of the volts is lost: as much as was measured on a working board, always the same, see ``Values.losses``.

Three answers matter to the rest of the laptop: ``alive`` - the first converter has enough voltage, ``feeds`` - the
adapter carries the bus, ``told`` - the controller sees "adapter present". A broken part can split them.
"""
from collections import ChainMap, namedtuple

NOMINAL = 10                    # milliohm: with such a shunt one unit of a current register is one milliampere
EFFICIENCY = 0.93               # of the converter: charging and helping go through it, the laptop itself does not
MAX_CHARGE = 8128               # mA, the highest charge current of the chip
HELP = {0: (1.07, 0.93), 1: (1.15, 0.85)}       # of the limit in 3F: the battery starts to help, stops to help (bit 5 of 37)
TRIP_AFTER, TRIP_REST = 0.1, 1.0            # s: an overloaded adapter gives up, then tries again. Assumed
CAUSES = {5: 'ICRIT', 4: 'INOM', 3: 'IDCHG', 2: 'VSYS'}
DROP, UVLO, WAKE = 0.3, 2.6, 0.57           # V: diode before VCC; the chip lives; ACDET wakes its inner supply (0.8 at most)
FIRST_WAIT, WAIT = 0.15, 1.3                # s: before an adapter is believed, the first time after the chip got power and later
ABOVE_PACK = (0.26, 0.06)                   # V: VCC must be so much above the battery to open, to stay open
TRIES, TRY_EVERY = 7, 1.3                   # a gate that does not rise: so many times, then closed for good
GATE = 6.0                                  # V: an open switch has its gate so much above its source
ACOC_LEAST = 50.0                           # mV on the shunt: the over-current limit is never lower
WATCHDOG = {0: None, 1: 5.0, 2: 88.0, 3: 175.0}
VSYS = (5.75, 6.0, 6.25, 6.5)
START, HOLD = 4.6, 3.7          # V on the bus: the first converter starts, stops (data sheet of the relative)
WEAK, WEAK_CHARGE = 2.5, 500    # a battery below so many volts gets no more than so many mA
BODY = 0.6                      # V: a punctured input switch leaves the diode of the other one in the way
LOOSE = ('VCC', 'ACDRV', 'BATDRV', 'IADP', 'BUS')           # points that hang on an answer that does not settle
LEAK = 3.2                      # V on a closed bus with an adapter in front of it
SAG_PULSE = 0.04                # s: the board itself asks the processor to slow down, about 27 ms by calculation
ILIM_ENOUGH = 0.12                          # V: below it the converter stands still
DEFAULTS = {0x12: 0xE108, 0x3B: 0xC210, 0x38: 0x0384, 0x37: 0x1A40, 0x3C: 0x4A54, 0x3D: 0x8120, 0x3A: 0, 0x14: 0, 0x15: 0, 0x39: 0x1800,
            0x3F: 0x1000}                   # registers after the chip got its power

# Broken parts around the chip. The branches below pull ACDET down: kOhm to ground, parallel to the lower resistor.
FAULTS = ('none', 'jack', 'heat', 'bus_short', 'top_open', 'bottom_open', 'acok_open', 'ilim_open', 'gate_leak', 'switch_short')
BRANCH = {'jack': 5.76, 'heat': 47.5}


def critical(register):
    """ICRIT in per cent of the limit, bits 15..11 of 3C."""
    code = register >> 11 & 31
    if code <= 1:
        return 110
    return 105 + 5 * code if code <= 25 else {26: 250, 27: 300, 28: 350, 29: 400, 30: 450}.get(code, 10_000)


def above(current, edge):
    return edge > 0 and current > edge


# path: whose switch is closed, 'adapter', 'battery' or None; bus: V; input, battery: mA (+ into the battery); short: no power left
# for charging. Through the diode of a punctured switch the adapter can carry a part of the load next to the battery.
Flow = namedtuple('Flow', 'path bus input battery helping short collapsed')
HEALTHY = {'input_fault': 'none', 'charge_manual': False, 'shunt_in_manual': False, 'shunt_bat_manual': False}


class PowerPath:
    def __init__(self, cfg, values):
        self.cfg, self.values = cfg, values
        self.source, self.acok, self.open = 'absent', False, False
        self.seen = self.over = self.chip = self.alive = False
        self.since, self.first, self.settled = None, True, False
        self.latched, self.tries, self.next_try = None, 0, 0.0
        self.rest_until, self.overload, self.trips = -1.0, 0.0, 0
        self.prochot, self.kicked, self.sag_until = [], 0.0, -1.0
        self.flow = Flow(None, 0.0, 0.0, 0.0, False, False, False)
        self.steady = True

    @classmethod
    def healthy(cls, cfg, values):
        """The same board with nothing broken: it lives through the same time and shows what should be."""
        return cls(ChainMap({**HEALTHY, 'shunt_in_r': float(values['shunt_input']), 'shunt_bat_r': float(values['shunt_battery'])}, cfg), values)

    # --- the input ----------------------------------------------------------------------------------------------

    @property
    def volts(self):
        return self.cfg['source_volts'] if self.cfg['adapter'] else 0.0

    @property
    def input_volts(self):
        """V at the input of the charger. Through a closed input nothing flows and nothing is lost."""
        return max(0.0, self.volts - self.values.losses[0]) if self.open else self.volts

    @property
    def acdet(self):
        """V at the pin where the chip measures the adapter."""
        fault, volts, v = self.cfg['input_fault'], self.input_volts, self.values
        if fault == 'top_open':
            return 0.0
        if fault == 'bottom_open':
            return min(volts, 7.0)              # the pin itself stands no more than 7 V
        if fault == 'bus_short':
            return volts * v['acdet_short'] / 19
        if fault in BRANCH:
            top, bottom = v['acdet_top'], v['acdet_bottom']
            low = bottom * BRANCH[fault] / (bottom + BRANCH[fault])
            return volts * v.acdet * (low / (top + low)) / (bottom / (top + bottom))
        return volts * v.acdet

    def _through_diode(self, now):
        """V that a punctured switch lets through past a closed input. An adapter that rests after an overload gives nothing."""
        around = self.volts - BODY if self.cfg['input_fault'] == 'switch_short' and not self.open and now >= self.rest_until else 0.0
        return around if around > UVLO else 0.0

    @property
    def feeds(self):
        """Does the adapter feed the laptop?"""
        return self.flow.path == 'adapter'

    @property
    def told(self):
        return self.acok and self.cfg['input_fault'] != 'acok_open'

    def update(self, now, pack, registers):
        """Moves the input switches. ``pack``: V of a battery that is connected, else 0."""
        v, volts, fault = self.values, self.input_volts, self.cfg['input_fault']
        supply, was = max(0.0, max(volts, pack) - DROP), self.acok
        self.chip = supply >= UVLO
        if not self.chip:
            self.first, self.latched = True, None
        if self.acdet < WAKE:
            self.latched = None                 # the adapter was taken out: everything may be tried again
        self.over = volts - DROP > (v['vcc_back'] if self.over else v['vcc_high'])      # compared at the supply pin, behind the diode
        self.seen = self.acdet >= v['acdet_off' if self.seen else 'acdet_on']
        good = self.seen and not self.over and volts - DROP - pack > ABOVE_PACK[self.acok] and self.chip and now >= self.rest_until
        self.since = None if not good else now if self.since is None else self.since
        wait = 0.0 if not self.settled else FIRST_WAIT if self.first or not registers.get(0x37, 0) >> 12 & 1 else WAIT
        self.settled = True                     # what was plugged in before the start has been believed long ago
        self.acok = bool(good and (self.acok or now - self.since >= wait - 1e-6))
        if self.acok and not was:
            self.first, self.tries, self.next_try = False, 0, now
        if was and not self.acok and not self.over:
            registers[0x14] = 0                 # the chip forgets the charge current by itself
        if self.acok and not self.latched and fault == 'gate_leak' and now >= self.next_try - 1e-6:
            self.tries, self.next_try = self.tries + 1, now + TRY_EVERY
            if self.tries >= TRIES:
                self.latched = 'gate'
        self.open = self.acok and not self.latched and fault not in ('gate_leak', 'bus_short')
        self.source = self._word(good, now)

    def _word(self, good, now):
        if not self.cfg['adapter']:
            return 'absent'
        if self.latched:
            return 'latched'
        if self.over:
            return 'high'
        if now < self.rest_until:
            return 'tripped'
        if not good:
            return 'low'
        return 'delay' if not self.acok else 'ok' if self.open else 'retry'

    # --- one answer for voltages and currents -------------------------------------------------------------------

    def ilim(self):
        return 0.0 if self.cfg['input_fault'] == 'ilim_open' or not self.alive else self.values['ilim']

    def may_convert(self, now, registers):
        """Is the converter allowed to move, for charging or for helping?"""
        limit = WATCHDOG[registers.get(0x12, 0) >> 13 & 3]
        return self.open and self.ilim() > ILIM_ENOUGH and (limit is None or now - self.kicked < limit)

    def allowed(self, now, battery, registers):
        """The firmware has allowed the charge and there is a battery to take it."""
        return bool(self.may_convert(now, registers) and battery.connected and not registers.get(0x12, 1) & 1
                    and registers.get(0x14) and registers.get(0x15) and not battery.full)

    def solve(self, now, need, battery, registers):
        """``need``: watts of the laptop -> Flow. Nothing is remembered here."""
        cfg, around = self.cfg, self._through_diode(now)
        bus = max(0.0, self.input_volts - self.values.losses[1]) if self.open else around if not battery.gives or around > battery.at(0) / 1000 else 0.0
        if not bus:
            current = battery.gives and cfg['input_fault'] != 'bus_short' and battery.feed(need)
            if around and (current is None or battery.at(-current) < 1000 * around):
                # Alone the battery would sag below what comes through the diode: both carry the load at that voltage
                current = (1000 * battery.emf - 1000 * around) / battery.ohm
                return Flow('battery', around, need / around * 1000 - current, -current, False, False, False)
            if current is False or current is None:
                left = LEAK if self.volts > 6 and cfg['input_fault'] != 'bus_short' else 0.0
                return Flow(None, left, 0.0, 0.0, False, False, current is None)
            return Flow('battery', battery.at(-current) / 1000, 0.0, -current, False, False, False)
        limit = registers.get(0x3F, 0) * NOMINAL / cfg['shunt_in_r']        # real mA
        flow, helping, short = 0.0, False, False
        if self.allowed(now, battery, registers):
            flow, short = self._charge(need, battery, bus, limit, registers)
        option, seen = registers.get(0x37, 0), cfg['shunt_in'] if cfg['shunt_in_manual'] else need / bus * 1000
        ready = option & 4 and limit > 1536 and registers.get(0x14) and registers.get(0x15) and self.may_convert(now, registers)
        if not flow and ready and battery.gives and seen > HELP[option >> 5 & 1][self.flow.helping] * limit:
            # By its own sensor the chip takes the surplus from the battery; a lying sensor never lets it stop
            surplus = need if cfg['shunt_in_manual'] else max(0.0, need - limit / 1000 * bus)
            most = registers.get(0x39, 0) * NOMINAL / cfg['shunt_bat_r']
            flow = -min(most, battery.most(surplus / EFFICIENCY))
            helping = flow < 0                  # a battery without volts cannot help
        carried = flow * battery.at(flow) / 1e6                             # W at the battery, + into it
        drawn = need + (carried / EFFICIENCY if carried > 0 else carried * EFFICIENCY)
        return Flow('adapter', bus, max(0.0, drawn) / bus * 1000, flow, helping, short, False)

    def _charge(self, need, battery, bus, limit, registers):
        """-> mA into the battery, and whether the load has left nothing for it."""
        cfg, order = self.cfg, registers.get(0x14, 0) * NOMINAL / self.cfg['shunt_bat_r']
        if cfg['charge_manual']:                # a broken charger: gives its own, whatever it was told
            return float(cfg['charge_current']), False
        want = order
        if cfg['shunt_bat_manual']:             # the loop turns until its sensor agrees with the order, and it never does
            exact = cfg['smooth_locks'] and abs(cfg['shunt_bat'] - order) < 0.5     # it froze at the order: nothing to correct
            want = order if exact else 0.0 if cfg['shunt_bat'] >= order else float(MAX_CHARGE)
        want = min(want, battery.takes(registers.get(0x15, 0)))
        if battery.at(0) < WEAK * 1000:
            want = min(want, WEAK_CHARGE)
        if cfg['shunt_in_manual'] and not (cfg['smooth_locks'] and abs(cfg['shunt_in'] - limit) < 0.5):
            return (0.0, True) if cfg['shunt_in'] >= limit else (want, False)
        room = (limit / 1000 * bus - need) * EFFICIENCY
        return (0.0, True) if room <= 0 else (min(want, battery.accepts(room)), False)

    def accept(self, flow):
        """This is how it is now. -> is the first converter fed?"""
        self.flow = flow
        self.alive = flow.path is not None and flow.bus >= (HOLD if self.alive else START)
        return self.alive

    # --- what needs time ----------------------------------------------------------------------------------------

    def protect(self, now, seconds, battery, registers):
        """An overload of the adapter, over-current of the input, PROCHOT. -> True when a switch has to move."""
        cfg, flow = self.cfg, self.flow
        heavy = cfg['source_manual'] and flow.input * self.volts / 1000 > cfg['source_watts']
        self.overload = self.overload + seconds if heavy else 0.0
        limit, option = registers.get(0x3F, 0) * NOMINAL / cfg['shunt_in_r'], registers.get(0x37, 0)
        edge = (2.0 if option >> 9 & 1 else 1.25) * limit * critical(registers.get(0x3C, 0)) / 100
        self.requests(registers, battery)
        if self.overload >= TRIP_AFTER:
            self.rest_until, self.overload = now + TRIP_REST, 0.0
            self.trips += 1
            return True
        if self.open and option >> 10 & 1 and self.sensed_input > max(edge, ACOC_LEAST / cfg['shunt_in_r'] * 1000):
            self.latched = 'acoc'               # closed until the adapter is taken out
            return True
        return False

    @property
    def sensed_input(self):
        return self.cfg['shunt_in'] if self.cfg['shunt_in_manual'] else self.flow.input

    @property
    def sensed_battery(self):
        return self.cfg['shunt_bat'] if self.cfg['shunt_bat_manual'] else self.flow.battery

    def requests(self, registers, battery):
        """PROCHOT inside the charger, for the currents as they are now. Whether it reaches the processor depends on +5VS, see sim.py."""
        limit, profile = registers.get(0x3F, 0) * NOMINAL / self.cfg['shunt_in_r'], registers.get(0x3D, 0)
        system = battery.millivolts / 1000 if battery.connected else self.flow.bus      # measured at the battery pin
        hit = {5: above(self.sensed_input, limit * critical(registers.get(0x3C, 0)) / 100), 4: above(self.sensed_input, limit * 1.1),
               3: above(-self.sensed_battery, (profile >> 10) * 512 * NOMINAL / self.cfg['shunt_bat_r']),
               2: 0 < system < VSYS[registers.get(0x3C, 0) >> 6 & 3]}
        # Without the adapter only battery current and system voltage count, and only when the low-power mode (bit 15 of 12) is off
        alive = self.chip and not registers.get(0x12, 0x8000) >> 15
        awake = {5: self.acok, 4: self.acok, 3: alive, 2: alive}
        self.prochot = [CAUSES[bit] for bit in CAUSES if awake[bit] and profile >> bit & 1 and hit[bit]]
        registers[0x3A] = registers.get(0x3A, 0) | sum(1 << bit for bit in CAUSES if CAUSES[bit] in self.prochot)

    # --- the multimeter -----------------------------------------------------------------------------------------

    def pins(self, battery, registers):
        """V at the pins of the chip and next to it. None = nobody can promise a number, 'closed', 'jerks'."""
        v, volts, fault, acdet, flow = self.values, self.input_volts, self.cfg['input_fault'], self.acdet, self.flow
        pack = battery.at(flow.battery) / 1000 if battery.gives else 0.0
        gain = 40 if registers.get(0x12, 0) >> 4 & 1 else 20
        shown = dict(
            INPUT=volts, VCC=max(0.0, max(volts, pack) - DROP), ACDET=None if fault == 'bottom_open' and volts > 7 else acdet,
            REGN=0.0 if acdet < 0.5 or not self.chip else None if acdet < 0.8 else v['regn'], ACOK=v['acok'] if self.told else 0.0,
            ACDRV=volts + GATE if self.open else 'jerks' if self.acok and fault == 'gate_leak' and not self.latched else 'closed',
            BATDRV=flow.bus + GATE if flow.path == 'battery' and self.chip else 'closed', ILIM=self.ilim(),
            IADP=min(3.3, flow.input * self.cfg['shunt_in_r'] * gain / 1e6) if self.acok else 0.0,
            BUS=flow.bus, AC_IN=3.3 if self.alive and not self.told else 0.0)
        if not self.steady:
            shown.update(dict.fromkeys(LOOSE))
        return {name: round(x, 3) if isinstance(x, float) else x for name, x in shown.items()}
