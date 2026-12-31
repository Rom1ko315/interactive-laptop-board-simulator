"""The board around the controller: what is measured, what is assumed - see `facts` in strings_en.json."""
import collections
import heapq
import sys

from ec_emulator import nds32
from ec_emulator.board import INT_ADAPTER, INT_POWER_BUTTON, pin_index
from ec_emulator.cpu import IO_BASE, IO_SIZE
from ec_emulator.laptop import BATTERY, CHARGER, ESPI_READY, ESPI_SUS_WARN, Charger, Laptop
from ec_emulator.smbus import CHANNELS, PROTOCOLS, START, Device, Transfer
from ec_emulator.versions import FirmwareError

from . import windows
from .peci import Peci
from .power import DEFAULTS
from .rails import Rails
from .wiring import ENABLES, LINES, Wiring

TEMPERATURE, THERMISTORS = (0, 0x48), (0, 0x3F)     # 90 and 7E on the wire
INT_LID = 107           # found by running: B1 low + this interrupt switches H7 (backlight) off
SPEED = 2_000_000       # instructions per model second; an assumption
FORCE_OFF = 4.0         # seconds; the usual override time of an Intel chipset, assumed
REBOOT_LOW = 0.154      # PLT_RST# low during a restart, measured on the board


class LiveCharger(Charger):
    """The registers of the chip: what they hold after power-on, bits 11 and 1 of 37 and 3A that a read clears."""

    def __init__(self):
        super().__init__(True)
        self.registers.update(DEFAULTS)
        self.ordered = set()                    # registers the firmware has written since then
        self.adapter, self.helping, self.pulse, self.kicked = True, False, False, False

    def write(self, command, data):
        super().write(command, data)
        self.ordered.add(command)
        if command in (0x14, 0x15):
            self.kicked = True                  # these two writes feed the watchdog

    def value(self, command):
        data = Device.value(self, command)
        if command == 0x3A and not self.pulse:
            self.registers[0x3A] = 0
        if command == 0x37:                     # two bits belong to the chip: 11 it sees the adapter, 1 the battery is helping now
            data = [data[0] & ~2 | (2 if self.helping else 0), data[1] & ~8 | (8 if self.adapter else 0)]
        return data

    def holds(self):
        """All registers as they would be read now, without the side effects of reading."""
        shown = dict(self.registers)
        shown[0x37] = shown[0x37] & ~0x0802 | (0x0800 if self.adapter else 0) | (2 if self.helping else 0)
        return shown


class Board415(Laptop):
    """``times``: ms of the supplies (values.py). ``faults``: what is broken in them (rails.py). ``halt_on_access``: stop after the next pin change or transfer.
    ``autostart``: asked whenever the chipset gets its supply: does it power on by itself?"""

    def __init__(self, image, code, adapter, missing=(), chipset_silent=False, times=None, autostart=lambda: False,
                 wiring=None, faults=None):
        self.wiring = wiring or Wiring()
        self.told = {}
        self.source, self.since = {}, {}        # line -> level its driving end gives, and since when
        self.far = {}                   # output pin -> level the far end receives
        self.hanging, self.dipped, self.delays = set(), {}, {}
        self.plans = {}                 # line -> (why, timer): a late or a lost signal
        self.era = self.run_era = 0     # of the chipset: whatever it planned before a reset is void
        self.on_supplies = self.on_reset = self.on_settled = lambda: None       # the simulator listens
        self.low_until = self.ready_at = 0.0    # the reset stays down until the first, and for t_chipset after the second
        self.talk = None                # the computer on ports 62 and 66, while there is one
        self.driven = set()             # pins the firmware has made outputs
        self.site_of = []               # parallel to self.events
        self.halt_on_access = False
        self.journal = True             # remember which instruction touched a pin or the bus
        self.single = {}
        self.unmodelled = collections.Counter()     # reads of registers that have no behaviour here
        self.raw = None                 # a list of lines (time, stream, text, address) while somebody watches
        self.raw_streams = ()
        self.calls = {}
        self.tree = None                # the supplies; not before the board itself is ready
        self.chip = dict(rsmrst=0, pwrok=0, sys=0)      # what the chipset sees behind the diodes
        self.supplies = False, False
        self.autostart = autostart
        self._hold = 0
        self.reset_line = 0
        try:
            super().__init__(image, adapter=adapter, rating=code, missing=missing, speed=SPEED,
                             status_bit=True, chipset_silent=chipset_silent)
            self.adc_known = True
        except FirmwareError:           # the analogue inputs were not found: they stay at zero
            self.events, self.site_of = [], []
            super().__init__(image, adapter=adapter, rating=None, missing=missing, speed=SPEED,
                             status_bit=True, chipset_silent=chipset_silent)
            self.adc_known = False
        self.set_input('I4', 0)
        self.size = len(image)
        wait = self.addresses.found['wait_for_pin']
        if wait is not None:
            self.pc_hooks[wait] = lambda: self.waits.append((self.time, self.R[0], self.R[1], self.R[3]))
        windows.install(self)
        for channel in self.smbus.channels:
            offset = channel.base + 1
            old = self.write_hooks[offset]
            self.write_hooks[offset] = lambda o, v, old=old: self._bus_control(old, o, v)
        self.start_key_scanner()
        self.peci = Peci(self)
        self.far = {name: LINES[name][1] for name in ENABLES}       # until the firmware drives them the pulls do
        self.tree = Rails(self, {**TIMES, **(times or {})}, faults if faults is not None else {}, self.missing)
        self.tree.update()

    def found(self, name):
        address = self.addresses.found[name]
        return None if address is None else self.mem[address]

    def read8(self, a):
        if IO_BASE <= a < IO_BASE + IO_SIZE and a & 0xFFFF not in self.read_hooks:
            offset = a & 0xFFFF
            self.unmodelled[offset] += 1
            if self.raw is not None and 'registers' in self.raw_streams:
                self._raw('registers', f'R F0{offset:04X} = {self.io[offset]:02X}')
        return super().read8(a)

    def write8(self, a, value):
        if self.raw is not None and 'registers' in self.raw_streams and IO_BASE <= a < IO_BASE + IO_SIZE \
                and a & 0xFFFF not in self.write_hooks:
            self._raw('registers', f'W F0{a & 0xFFFF:04X} = {value:02X}')
        super().write8(a, value)

    def _raw(self, stream, text, site=False):
        self.raw.append((self.time, stream, text, self.site() if site is False else site))

    def _vector(self):
        number = super()._vector()
        if self.raw is not None and 'interrupts' in self.raw_streams and number != 0x0F \
                and sys._getframe(1).f_code.co_name == '<lambda>':      # the firmware itself is asking
            self._raw('interrupts', f'INT {number - 16} (0x{number:02X})')
        return number

    def host_writes(self, value, is_command):
        if self.raw is not None and 'host' in self.raw_streams:
            self._raw('host', f'PC -> EC  port {64 if is_command else 60}h  {value:02X}', None)
        super().host_writes(value, is_command)

    def host_reports(self, command, data):
        if self.raw is not None and 'host' in self.raw_streams:
            self._raw('host', f'PC -> EC  message port  {command:02X} {data:02X}', None)
        super().host_reports(command, data)

    def poke(self, address, value):
        """One byte in the memory of the emulator, at once. Ready-made blocks with this byte are thrown away."""
        self.mem[address] = value
        if address < 0x80000:
            for blocks in (self.blocks, self.single):
                for start in [a for a in blocks if a <= address < a + 4 * blocks[a][1]]:
                    del blocks[start]
            self.calls.clear()
            self.recheck()

    # --- which instruction did it ---------------------------------------------------------

    def site(self):
        """Address of the instruction being executed. Costs nothing until it is asked for."""
        frame = sys._getframe(1)
        while frame is not None:
            owners = self.line_map.get(frame.f_code.co_filename)
            if owners:
                line = frame.f_lineno - 2
                return owners[line] if 0 <= line < len(owners) else None
            frame = frame.f_back
        return None

    def callers(self, limit=6):
        """Return addresses on the stack that really stand after a call. A reading of the stack, not a proof."""
        chain, sp = [], self.R[31]
        words = [self.R[30]]
        if 0x80000 <= sp < 0x8FF00:
            words += [int.from_bytes(self.mem[sp + 4 * i:sp + 4 * i + 4], 'little') for i in range(48)]
        for word in words:
            if 0x200 < word < self.size and not word & 1 and self._after_call(word) and (not chain or chain[-1] != word):
                chain.append(word)
                if len(chain) == limit:
                    break
        return chain

    def _after_call(self, address):
        known = self.calls.get(address)
        if known is None:
            known = False
            for size in (4, 2):
                try:
                    ins = nds32.decode(self.mem.__getitem__, address - size)
                except (nds32.UnknownInstruction, IndexError):
                    continue
                if ins.size == size and ins.end and ins.end[0] in ('call', 'call_reg', 'branch_call'):
                    known = True
                    break
            self.calls[address] = known
        return known

    def note(self, kind, *details):
        super().note(kind, *details)
        mine = kind in ('output', 'to host', 'to chipset')
        site = self.site() if self.journal and mine else None
        self.site_of.append((site, self.callers() if site is not None else []))
        if self.raw is not None and kind in ('output', 'input', 'to host'):
            stream = 'host' if kind == 'to host' else 'pins'
            if stream in self.raw_streams:
                self._raw(stream, f'EC -> PC  port 60h  {details[0]:02X}' if stream == 'host' else
                          f"{'OUT' if kind == 'output' else 'IN '} {details[0]} = {details[1]}", site)
        if mine and self.halt_on_access:
            self.halt = True
            self.recheck()

    def _bus_control(self, old, offset, value):
        before = len(self.smbus.log)
        mine = offset == CHANNELS[0][0] + 1 and value & START
        state = self.wiring.bus()[0] if mine and self.wiring.broken else 'ok'
        address = self.io[offset + 2] >> 1
        if state in BAD_BUS:
            self._bad_start(state, offset, value)
        elif mine and self.delays.get(address):         # a slow device holds the clock before it answers
            self.io[offset] = value & ~START
            self.smbus.channels[0].status |= 1
            wait, self.delays[address] = self.delays[address], 0

            def go():
                old(offset, value)
                self.delays[address] = wait
                self.smbus.log[-1].site, self.smbus.log[-1].chain = None, []
            self.after(wait / 1000, go)
        else:
            old(offset, value)
        if len(self.smbus.log) > before:
            transfer = self.smbus.log[-1]
            transfer.site, transfer.chain = (self.site(), self.callers()) if self.journal else (None, [])
            if self.halt_on_access:
                self.halt = True
                self.recheck()

    def _bad_start(self, state, offset, value):
        """The lines do not obey: there is no START on the wires, and the controller reports a failure."""
        c = self.smbus.channels[0]
        self.io[offset] = value & ~START
        c.status, c.phase = c.status | 1, None
        command, address_byte = self.io[c.base + 2], self.io[c.base + 3]
        protocol = value >> 2 & 7
        transfer = c.transfer = Transfer(self.time, 0, address_byte >> 1, PROTOCOLS[protocol], address_byte & 1,
                                         None if protocol in (0, 7) else command, False)
        transfer.fault = state
        self.smbus.log.append(transfer)
        bits, delay = BAD_BUS[state]

        def failed():
            c.status = c.status & ~1 | bits
            self.raise_interrupt(c.interrupt)
        self.after(delay, failed)

    # --- stepping ---------------------------------------------------------------------------

    def step(self, until_access=False, seconds=2.0):
        normal, self.blocks, self.block_limit = self.blocks, self.single, 1
        self.halt_on_access = until_access
        try:
            if until_access:
                self.run(seconds=seconds)
            else:
                self.run(instructions=1)
        finally:
            self.blocks, self.block_limit, self.halt_on_access, self.halt = normal, 64, False, False

    # --- surroundings -------------------------------------------------------------------------

    # what the supplies ask and tell
    def at_board(self, line):
        return self._s3 if line == 'S3' else self._s4 if line == 'S4' else self.far.get(line, 0)

    def net(self, line):
        """A "ready" line as the rest of the board has it: the controller's pin may be cut off from it."""
        if not self.wiring.broken or self.wiring.get(line)['cut'] == 'far':
            return self.given(line)
        return self.wiring.level(line, self.given)

    def one_wire(self, line):
        """All lines that are one conductor with the board's end of this one."""
        if not self.wiring.broken or self.wiring.get(line)['cut'] == 'far':
            return line,
        return tuple(sorted(o for o in self.wiring.group(line) if self.wiring.get(o)['cut'] != 'far'))

    def forced(self, line):
        """What holds this conductor whatever its own ends say: 'gnd', 'vcc', 'one' (a signal that is made high) or None."""
        if line not in self.wiring.broken and len(self.one_wire(line)) == 1:
            return None
        shorts = {self.wiring.get(o)['short'] for o in self.wiring.group(line)} if self.wiring.get(line)['cut'] != 'far' else set()
        if shorts & {'gnd', 'vcc'}:
            return 'gnd' if 'gnd' in shorts else 'vcc'
        return 'one' if self.net(line) and any(self.wiring.get(o)['mode'] == 'one' for o in self.one_wire(line)) else None

    def ready(self, line, level):
        if self.source.get(line) != level:
            self.change_input(line, level)

    def settled(self):
        """The supplies are worked out: what does the chipset see? Diodes hold its lines down without asking the firmware."""
        first, seen = self.net('I4'), self.chip
        rsmrst = int(self.at_board('H3') == 1 and self.at_board('H4') == 1 and first and self.tree.on['PG_AUX'])
        pwrok = int(self.at_board('H5') == 1 and self.net('I3') and first)
        ready = int(pwrok and self.at_board('H6') == 1)
        before, self.chip = seen, dict(rsmrst=rsmrst, pwrok=pwrok, sys=ready)
        if rsmrst != before['rsmrst']:
            self.era += 1
            if rsmrst:
                self.later(self.tree.times['t_espi'] / 1000, self._espi_up)
                if self.autostart() and not self.chipset_silent:
                    self.later(self.tree.times['t_autostart'] / 1000, self._start_by_itself)
            else:
                self.io[ESPI_READY] = self.io[ESPI_SUS_WARN] = 0
                self._chipset_signals(0, 0, 0)
        if before['pwrok'] and not pwrok:
            self.run_era += 1
        if before['pwrok'] and not pwrok and self.reset_line:
            self.note('chipset', 'PWROK fell')          # PLTRST# follows at once; what else the chipset does is not established
            self._chipset_signals(self._s3, self._s4, 0)
        if ready and not before['sys']:
            self.ready_at = self.time
            if self._s3:
                self._plan_release()
        supplies = self.tree.on['5VS'], self.tree.on['3VS']
        if supplies != self.supplies:
            self.supplies = supplies
            self.on_supplies()
        self.on_settled()

    def later(self, seconds, action, running=False):
        """The chipset plans something. A reset in between makes the plan void; ``running``: a lost PWROK does too."""
        era = self.era, running and self.run_era
        self.after(seconds, lambda: action() if era == (self.era, running and self.run_era) else None)

    def _espi_up(self):
        self.io[ESPI_READY] = 3
        self.note('chipset', 'eSPI ready')

        def warn():
            self.io[ESPI_SUS_WARN] = 0x11
            self.note('chipset', 'SUS_WARN#=1')
        self.later(0.005, warn)

    def _chipset_button(self):
        if self.chipset_silent:
            self.note('chipset', 'saw the button and did not answer')
            return
        self.note('chipset', 'saw the button')
        self._chipset_signals(0, 1, 0)
        self.later(0.03, lambda: self._chipset_signals(1, 1, 0))

    @property
    def release_at(self):
        """Both have to be over: the time of a restart and the wait after everything became ready."""
        return max(self.low_until, self.ready_at + self.tree.times['t_chipset'] / 1000)

    def _plan_release(self):
        self.later(max(0.0, self.release_at - self.time), self._reset_goes_away, True)

    def _reset_goes_away(self):
        if self.chip['sys'] and self._s3 and not self.reset_line and self.time >= self.release_at - 1e-6:
            self._chipset_signals(1, 1, 1)

    # --- lines: what really arrives at a pin or at the board ---------------------------------------

    INTERRUPTS = {'B0': INT_ADAPTER, 'B1': INT_LID, 'B3': INT_POWER_BUTTON}

    def given(self, name, level=None):
        """What the driving end gives now, with the chosen mode of the signal."""
        level = self.source.get(name, 1) if level is None else level
        return self.wiring.signal(name, level, self.since.get(name, 0.0), self.time, self.dipped.get(name, 0.0))

    def _drive(self, name, level):
        if self.source.get(name) != level:
            self.source[name], self.since[name] = level, self.time
            self._plan(name)

    def set_input(self, name, level):
        """The first level of a pin: nobody is told."""
        self._drive(name, level)
        value = self._arrives(name)
        if value is not None:
            super().set_input(name, value)
        self.told[name] = self.inputs.get(pin_index(name))

    def _plan(self, name):
        """A late or a lost signal changes by itself later."""
        w = self.wiring.get(name)
        plan = (w['mode'], w['value'], self.since.get(name))
        if self.plans.get(name, (None, None))[0] == plan:
            return                              # nothing new: the timer is already there
        _, old = self.plans.pop(name, (None, None))
        if old:                                 # one timer for a line, whatever a person tries
            self._events[:] = [e for e in self._events if e[2] is not old]
            heapq.heapify(self._events)

        def due():
            self.refresh(name)
        if w['mode'] == 'late':
            self.after(w['value'] / 1000 + 1e-5, due)
        elif w['mode'] == 'lost' and w['value'] > self.time:
            self.at(w['value'] + 1e-5, due)
        else:
            return
        self.plans[name] = plan, due

    def _arrives(self, name):
        """Level at an input pin, or None: the pin hangs and nobody chose what it reads."""
        if not self.wiring.broken or name not in LINES:
            return self.source.get(name, 1)
        w = self.wiring.get(name)
        level = None if w['cut'] == 'pin' else self.wiring.level(name, self.given)
        if level is None:
            self.hanging.add(name)
            return w['hang'] if w['hang'] in (0, 1) else None
        self.hanging.discard(name)
        return level

    def change_input(self, name, level, interrupt=None):
        self._drive(name, level)
        for line in (name, *sorted(self.wiring.group(name) - {name})) if self.wiring.broken else (name,):
            self._tell(line, interrupt if line == name else None, line == name and not self.wiring.broken)

    def _tell(self, name, interrupt=None, always=False):
        """Note a new level of an input pin and wake the firmware. ``always``: as the original model did."""
        before = self.told.get(name)
        value = self._arrives(name)
        if value is not None:
            super().set_input(name, value)
        after = self.inputs.get(pin_index(name))
        self.told[name] = after
        if always or after != before:
            self.note('input', name, after)
            interrupt = interrupt or self.INTERRUPTS.get(name)
            if interrupt is not None:
                self.raise_interrupt(interrupt)

    def refresh(self, name):
        """Work out one line again after its damage or its mode has changed."""
        if LINES[name][0] == 'in':
            self._tell(name)
            if name in READY:
                self.tree.update()
        elif LINES[name][0] == 'out':
            self._received(name, self.output(name))

    def rewire(self, line=None):
        """A line was cut, shorted, soldered back or got another mode."""
        self.hanging.clear()
        w = self.wiring.get(line) if line else {}
        if w.get('mode') == 'dip':
            self.dipped[line] = self.time + w['value'] / 1000
            self.after(w['value'] / 1000 + 1e-5, lambda: self.refresh(line))
        for name in LINES:
            if name in self.wiring.broken:
                self._plan(name)
            self.refresh(name)
        state, scl, sda = self.wiring.bus()
        self.read_hooks[CHANNELS[0][3]] = lambda _: 4 | sda << 1 | scl

    def bounce(self):
        """Hanging pins a person told to bounce."""
        for name in list(self.hanging):
            if self.wiring.get(name)['hang'] == 'bounce':
                super().set_input(name, 1 - self.inputs.get(pin_index(name), 1))
                self._noted(name)

    def _noted(self, name):
        self.told[name] = self.inputs[pin_index(name)]
        self.note('input', name, self.told[name])
        if name in self.INTERRUPTS:
            self.raise_interrupt(self.INTERRUPTS[name])

    def _received(self, name, level):
        """What reaches the board; the model of the board hears only real changes."""
        idle = name in ENABLES and name not in self.driven          # still an input after the start: only the pull speaks
        level = self.wiring.at_far(name, None if idle else self.given(name, level))
        if self.far.get(name) != level:
            self.far[name] = level
            self._board_reacts(name, level)

    def output_changed(self, name, level):
        self.driven.add(name)
        if name in LINES:
            self._drive(name, level)
            if name in self.wiring.broken:
                self._received(name, level)
                return
            self.far[name] = level
        self._board_reacts(name, level)

    def _board_reacts(self, name, level):
        if name in ENABLES or name in ('H3', 'H4', 'H5', 'H6'):
            self.tree.update()          # the supplies follow, and behind them the chipset
        if name == 'B5':
            self._hold += 1
            if not level and self.chip['rsmrst']:
                mine = self._hold
                if self.io[ESPI_SUS_WARN] & 1 and not self._s4:
                    self.later(0.02, self._chipset_button)
                self.later(FORCE_OFF, lambda: self._force_off(mine))

    def _start_by_itself(self):
        if self.chipset_silent or self._s4:     # it fell silent after this was planned, or the button was faster
            return
        self.note('chipset', 'autostart')
        self._chipset_signals(0, 1, 0)
        self.later(0.03, lambda: self._chipset_signals(1, 1, 0))

    def _force_off(self, mine):
        if mine == self._hold and self._s3 and not self.chipset_silent:
            self.note('chipset', 'forced off')
            self.shut_down()

    def _chipset_signals(self, s3, s4, reset):
        fell, self.reset_line = self.reset_line and not reset, reset
        super()._chipset_signals(s3, s4, reset)
        if self.tree:
            self.tree.update()
        if fell:
            self.on_reset()

    def restart(self):
        self._chipset_signals(1, 1, 0)
        self.low_until = self.time + REBOOT_LOW
        self._plan_release()

    def fail(self, name, broken):
        """A power-good line is cut (or restored) while the laptop lives."""
        (self.missing.add if broken else self.missing.discard)(name)
        self.tree.update()

    def button(self, down):
        self.change_input('B3', 0 if down else 1, INT_POWER_BUTTON)

    def lid(self, closed):
        self.change_input('B1', 0 if closed else 1, INT_LID)


READY = ('I1', 'I2', 'I3', 'I4')
TIMES = dict(t_rise=0.9, t_aux=1.0, t_1v2=2.3, t_2v5=2.7, t_3vs=0.5, t_chipset=7.7, t_espi=135.0, t_autostart=300.0, I1=8.0, I2=0.7, I3=1.6, I4=1.5)      # as in board_values.json

# What the controller of the related IT83xx reports: bus error 08 or time-out 40, after so many seconds
BAD_BUS = {'sda_low': (0x08, 0.001), 'joined': (0x08, 0.001), 'scl_low': (0x40, 0.025), 'no_clock': (0x40, 0.025)}
__all__ = ['BATTERY', 'CHARGER', 'TEMPERATURE', 'THERMISTORS', 'Board415', 'LiveCharger', 'Device', 'ESPI_READY',
           'ESPI_SUS_WARN', 'pin_index']
