"""The simulator: one object, actions in, model time in, JSON-ready state out.

No sockets, threads or files here, so the same object can run in a browser through Pyodide. No words either: what it writes down
is codes and numbers, and the page puts the words in, so a run is the same run in every language.
Time goes in whole ticks of 20 ms: the same configuration and the same actions at the same ticks give the same result.
"""
import collections

from ec_emulator import nds32
from ec_emulator.cpu import EmulatorStop
from ec_emulator import versions
from ec_emulator.versions import FirmwareError

from . import first, images, links
from .actions import BEFORE, DEFAULTS, DEVICES, MAX_ACTIONS, RAM, RECORDED, BadAction, normalise, options as checked, weight
from .battery import Battery
from .board import BATTERY, CHARGER, TEMPERATURE, THERMISTORS, Board415, Device, LiveCharger
from .keyboard import LAYOUTS, Decoder
from .power import SAG_PULSE, PowerPath
from .rails import DIODES, meter, solve
from .scenarios import BUILDS, SCENARIOS
from .values import Values
from .windows import AFTER_BOOT, CELLS, CONSTANT, ENDS, FROM_BATTERY, NUMBER, OLD, PAGE, SETTLED, Windows, new_log, page_found
from .wiring import LINES, WHOLE, Wiring
from .words import bytes_text, describe, raw_bytes

TICK = 0.02
MEMORY = ('1V2', '2V5', 'VTT')
FORMAT = 'x415sim-7'        # of a saved run; the earlier ones were made with simpler models and still open
THERMTRIP = 130             # degrees: the processor stops by itself and the chipset removes the power. Intel, 11th generation UP3: "approximately 130"
RTC_ALIVE = 3.3             # V of the battery that still keep the clock and the BIOS settings; assumed
ROOM = 30                   # degrees around the laptop, assumed together with the rest of the heat
TRIES = 16                  # steps to one answer about the power; it needs three or four
NOMINAL_VOLTS, RATED = 19, (0.8, 0.95)          # 3F is this share of the current of an adapter with so many watts: seen in every known build
THERMAL_WAIT = 0.2         # s: three measurements in a row, sixteen a second
SHORTEST = 0.2              # s of model time: a shorter press of the power button the firmware takes for a bounce
RESET_RISE = 0.15           # s: the reset line of the controller rises through 100 kOhm and 1 uF
STANDBY_LOST = 0.6          # seconds without any reason to hold the controller's own supply (see facts)
STAGES = (0x50, 0x51, 0x15, 0x54, 0x55, 0x56, 0x57, 0x52)
PINS = ('A0', 'A1', 'A2', 'B4', 'B5', 'C0', 'D1', 'D5', 'E0', 'E1', 'E2', 'E3', 'E4', 'E5', 'E7', 'H3', 'H4', 'H5', 'H6', 'H7')
INPUTS = ('B0', 'B1', 'B3', 'C6', 'I1', 'I2', 'I3', 'I4')
FULL_SPEED = 5000           # turns a minute at full drive, assumed; the firmware finds its own drive for the speed it wants
FAN = dict(steady=2420, peak=2820, after=2580, spin_up=12.0, fall=15.0)     # measured on the board


# Values a person sets by hand -> the cell of the battery through which the firmware could learn about it
OWN = {'charge': 0x0D, 'percent': 0x0D, 'percent_manual': 0x0D, 'skew': 0x09, 'beyond': 0x09, 'volts': 0x09, 'volts_manual': 0x09, 'cell1': 0x09, 'cell2': 0x09, 'cells_manual': 0x09, 'battery_temp': 0x08,
       'ask_current': 0x14, 'ask_voltage': 0x15, 'ask_manual': 0x14, 'gauge': 0x0A, 'gauge_manual': 0x0A, 'charge_current': 0x0A,
       'charge_manual': 0x0A, 'input_fault': None, 'shunt_in_r': None, 'shunt_bat_r': None, 'shunt_bat': None, 'shunt_bat_manual': None, 'shunt_in': None, 'shunt_in_manual': None, 'source_volts': None,
       'source_watts': None, 'source_manual': None, 'cpu_temp': None, 'cpu_watts': None, 'rest_watts': None}
WATCHED = 10.0              # seconds after a change in which the answers are written down
SHARE = {'interrupts': 600, 'registers': 100}           # raw lines of one stream in one answer; any other stream may take 1500


class Sim:
    def __init__(self, strings, image=None, name='', **options):
        """``strings``: only its part "board" is read, the numbers of this board."""
        self.values = Values(strings['board'])
        self.defaults = {**DEFAULTS, **self.values.defaults}
        self.image, self.image_info = None, None
        self.cfg = {**self.defaults, **checked(options)}
        self.breakpoint, self.code_seen = None, None
        self.raw_streams, self.raw_rests, self.raw_asked = (), False, False     # chosen; stopped for a slow computer; a person wants it anyway
        self.journal = True
        self.paused, self.speed, self.pause_reason = False, 1.0, None
        self.player, self.forced_code = None, None
        if image:
            self.load(image, name)
        else:
            self.restart()

    # --- starting over ---------------------------------------------------------------------------

    def _fresh(self):
        self.ticks, self.left = 0, 0.0
        self.board, self.crash, self.offset = None, None, 0.0
        self.battery = Battery(self.cfg)
        self.gesture, self.pulled = None, None      # the slider that is being dragged; who went after the last hand, see links.py
        self.charger = LiveCharger()
        self.power, self.whole = PowerPath(self.cfg, self.values), PowerPath.healthy(self.cfg, self.values)
        self.was_alive = self.had_mains = self.waiting = False
        self.drew = 0.0                 # W in the last answer
        self.may_start = 0              # tick
        self.heard, self.turned = {}, 0.0           # cell of the battery -> its last answers; when its numbers turned
        self.filled = collections.deque([0.0], maxlen=8)        # when the battery renewed its numbers
        self.page_fits = None                       # do the numbers for Windows repeat the answers of the battery? None = not seen yet
        self.opened = -1                            # the last tick whose beginning has been carried out
        self.pc, self.pc_dead = None, False         # what the computer was at its last start; it lost its memory
        self.heat = float(self.cfg['cpu_temp'])
        self.noticed = {}
        self.streams = {k: collections.deque(maxlen=300) for k in ('all', 'charger', 'battery', 'sensors')}
        self.events = collections.deque(maxlen=400)
        self.keys = collections.deque(maxlen=60)
        self.decoder, self.pressed, self.releases = Decoder(), {}, {}
        self.told = 0
        self.no_reason = 0.0
        self.held, self.held_until, self.hot_for = None, None, 0.0      # why the controller is kept in reset by the board itself
        self.cleared = self.cfg['autostart']        # CMOS is cleared: the chipset powers on as soon as it is fed
        self.sensor = self._new_sensor()
        self.button_since = None
        self.pc_queue, self.last_reset = [], 0
        self.button_down, self.button_due = False, None
        self.asleep = False
        self.executed_before = 0
        self.stuck_since = None
        self.history, self.history_step, self.history_next = [], 0.5, 0.0
        self.fan_real, self.running_since = False, 0.0
        self.fan, self.fan_on, self.fan_held, self.fan_time = 0.0, False, False, 0.0
        self.waits = []
        self.initial, self.actions, self.written, self.complete = dict(self.cfg), [], 0, True
        self.patches, self.goal, self.known_code, self.missed = {}, None, {}, None
        self.wiring, self.marks, self.answers = Wiring(), {}, {}
        self.windows, self.windows_log = None, new_log()
        self.faults = {}                # broken supplies: part -> kind, see rails.py
        self.unmodelled = collections.Counter()
        self.raw, self.raw_lost, self.raw_number = collections.deque(maxlen=20000), 0, 0
        self.raw_noise = collections.deque(maxlen=20000)        # unknown registers: 5000 lines a second would push everything else out
        self.raw_beats = collections.deque(maxlen=20000)        # interrupts: 400 a second, the same reason

    def load(self, image, name=''):
        """Take a 128 KB image. The addresses come from its fingerprint or from a search in its code, never from another one."""
        self.image = bytes(image)
        info = images.known(self.image)
        version = images.VERSION.search(self.image)
        self.image_info = dict(name=name, sha256=images.sha256(self.image), size=len(self.image), **info,
                               addresses=versions.recognise(self.image).addresses.found, version=version.group().decode() if version else None,
                               model=version.group(1).decode() if version else None)
        self.image_info['first'] = first.plan(self.image, self.image_info['addresses']['key_table'])
        self.image_info['foreign'] = not (self.image_info['model'] or '').startswith(('X415EA', 'X515EA'))
        self.breakpoint, self.player = None, None           # nothing of the old run may touch the new image
        self.paused, self.pause_reason, self.left = False, None, 0.0
        self.restart()

    def restart(self):
        self._fresh()
        self._settle('start')

    @property
    def now(self):
        return self.ticks * TICK

    @property
    def adc_code(self):
        if self.forced_code is not None:        # used by why.py to try every code
            return self.forced_code
        return self.values.adc(self.adc_volts)

    @property
    def adc_volts(self):
        """At the power input of the controller."""
        supply = self.values['power_supply']
        w, whole = self.wiring.get('ADC'), supply * self.values.power_gain * self.cfg['r_bottom'] / (self.cfg['r_top'] + self.cfg['r_bottom'])
        if w['short'] and w['cut'] != 'pin':
            return supply if w['short'] == 'vcc' else 0.0
        if w['cut']:                            # hangs: the old level until a person chooses
            return {0: 0.0, 1: supply}.get(w['hang'], whole)
        top, bottom = self.wiring.get('R_TOP')['cut'], self.wiring.get('R_BOTTOM')['cut']
        return 0.0 if top else supply if bottom else whole

    # --- power of the controller itself -------------------------------------------------------------

    @property
    def fed(self):
        """The first converter has enough voltage: the controller can live."""
        return self.power.alive

    @property
    def mains(self):
        """The adapter really feeds the laptop."""
        return self.power.feeds

    @property
    def source(self):
        return self.power.source

    def _picture(self):
        """Everything that has to stand still before the answer is final."""
        p = self.power
        return p.source, p.flow, tuple(sorted(self.battery.guards)), self.board is None, p.told, p.latched, p.rest_until, self.consumption

    def _settle(self, reason=None, seconds=0.0):
        """One answer for the whole laptop at this moment: switches, bus, who lives on it, what they take, currents.

        Every step can change the one before (a converter goes out and takes nothing any more), so it is repeated until
        nothing moves. Within one moment things only go one way: a protection steps in and does not let go, whoever went
        out stays out. ``seconds``: only then slow things count: overloads, latches, timers.
        """
        power, battery = self.power, self.battery
        slow, word, was, need, steady = seconds > 0, power.source, power.flow.battery, self.consumption, power.steady
        battery.protect(release=True)
        power.steady = False
        for _ in range(TRIES):
            before = self._picture()
            r = self.charger.registers
            power.update(self.now, battery.at(0) / 1000 if battery.gives else 0.0, r)
            flow = power.solve(self.now, self.consumption, battery, r)
            battery.current = flow.battery
            battery.protect()
            if flow.battery < 0 and not battery.gives:
                continue                        # the pack has just let go: work it out without it
            self._follow(power.accept(flow), reason)
            reason = None
            if slow and power.protect(self.now, seconds, battery, r):
                slow = False
                continue
            slow = False
            if before == self._picture():
                power.steady = True
                break
        battery.flowed()
        power.requests(self.charger.registers, battery)
        if was * power.flow.battery <= 0 and was != power.flow.battery:
            self.turned = self.now
        self.charger.adapter, self.charger.helping, self.charger.pulse = power.acok, power.flow.helping, bool(power.prochot)
        self.drew = self.consumption
        self._settle_whole(need, seconds)
        if power.source != word and self.ticks:
            self._event('sim', 'source_' + power.source)
        if steady and not power.steady:
            self._event('sim', 'unsteady')

    def _keep_up(self):
        """Somebody has gone out or has come on since the last answer: work it out again, in the same moment."""
        if self.consumption != self.drew:
            self._settle()

    def _settle_whole(self, need, seconds):
        """The same moment on a board with nothing broken: what a multimeter should show.

        It has the same adapter, so an adapter that is too weak rests here too. ``need``: watts at the beginning of the moment.
        """
        whole, battery, r = self.whole, self.battery, dict(self.charger.registers)

        def answer(watts):
            whole.update(self.now, battery.at(0) / 1000 if battery.gives else 0.0, r)
            whole.accept(whole.solve(self.now, watts, battery, r))
        if seconds:
            answer(need)
            whole.protect(self.now, seconds, battery, r)
        for _ in range(2):
            answer(self.consumption if self.board else 0.3)

    def _follow(self, alive, reason):
        """The laptop after a change of its supply: the controller goes out or starts, and is told about the adapter."""
        gained = alive and (not self.was_alive or self.power.feeds and not self.had_mains)
        lost = self.was_alive and not alive
        self.was_alive, self.had_mains = alive, self.power.feeds
        if not self.power.chip:
            self.charger = LiveCharger()        # nobody feeds it: its registers are as after power-on
        if lost:
            empty = self.battery.connected and self.battery.charge <= 0
            self._power_down('collapsed' if self.power.flow.collapsed else 'empty' if empty else 'unfed')
        if not alive:
            self._all_dark()
        elif self.board is None:
            if gained or self.waiting:
                self.waiting = self.ticks < self.may_start      # never in the same moment in which it went out
                if not self.waiting:
                    self._power_up(reason or 'fed')
        elif self.board.source.get('B0') != 1 - self.power.told:
            self.board.plug_adapter(self.power.told)

    def _all_dark(self):
        """Without any voltage nobody remembers anything. Only the clock of the chipset lives on, as long as there is a battery."""
        if not (self.battery.connected and self.battery.emf >= RTC_ALIVE):
            self._clear_cmos()
        self.held, self.held_until, self.hot_for, self.button_since = None, None, 0.0, None
        self.asleep, self.waiting = False, False
        self.sensor = self._new_sensor()        # its limit is what the resistor says again

    def _clear_cmos(self):
        """There is no coin cell: a diode pair feeds the clock from the standby rail or from a pin of its own in the battery connector.

        Among what is lost is the choice "stay off when the power returns"; until the BIOS makes it again, the chipset powers on.
        """
        if not self.cleared:
            self.cleared = True
            self._event('sim', 'cmos_cleared')

    def _power_up(self, reason='start'):
        self.board = self.windows = None
        if not self.image or not self.fed or self.held:
            return
        cfg, self.crash = self.cfg, None
        try:
            board = Board415(self.image, self.adc_code, self.power.told, [n[3:] for n in cfg if n.startswith('no_') and cfg[n]],
                             cfg['chipset_silent'],
                             {**self.values.table('t_'), **{n[6:]: cfg[n] for n in cfg if n.startswith('delay_')}},
                             lambda: self.cleared, self.wiring, self.faults)
        except Exception as error:                      # an unknown image can fail in any way; it is shown, never hidden
            self._crashed(error, 0)
            return
        self.board, self.offset, self.no_reason = board, self.now, 0.0
        board.on_supplies, board.on_reset, board.on_settled = self._wire, self._computer_off, self._starved
        for address, value in self.patches.items():
            board.poke(address, value)
        self.heard, self.page_fits, self.button_due = {}, None, None       # its memory is empty again
        self.code_seen = self.adc_code
        self._watch_raw()
        board.journal = self.journal
        board.set_input('C6', 1 if cfg['battery'] == 'none' else 0)
        board.set_input('B1', 0 if cfg['lid'] else 1)
        if self.button_down and reason != 'button':
            board.set_input('B3', 0)            # the finger is still there, and it will be taken away in its time
        board.rewire()
        self.pressed, self.releases = {}, {name: due for name, due in self.releases.items() if name == 'power'}
        self.pc_queue, self.last_reset, self.asleep, self.stuck_since = [], 0, False, None
        self._wire()
        self._event('sim', reason)
        self._apply_breakpoint()

    def _power_down(self, reason):
        if self.board:
            self.executed_before += self.board.executed
            self.unmodelled.update(self.board.unmodelled)
        self.board = self.windows = None
        self._computer_off()
        self.may_start = self.ticks + 1
        self._event('sim', reason)

    # --- two ways in which the board resets the controller without asking it ------------------------------------

    def _new_sensor(self):
        return Device({0: 0, 1: 0, 0xFE: 0x50, 0x0B: round(self.values['sensor_limit'])})

    def _lit(self, *supplies):
        """Are these supplies there now?"""
        return bool(self.board and self.board.tree) and all(self.board.tree.on[s] for s in supplies)

    @property
    def limit(self):
        """Degrees at which the sensor pulls the reset line; the firmware writes its own number there."""
        return self.sensor.registers[0x0B] & 0xFF

    def _guards(self):
        cfg = self.cfg
        hot = self.fed and cfg['board_sensor'] and cfg['thermal_out'] == 'ok' and cfg['board_temp'] > self.limit
        self.hot_for = self.hot_for + TICK if hot else 0.0
        stuck = self.fed and cfg['thermal_out'] == 'stuck'
        if not self.button_down or not self.fed:
            self.button_since = None
        elif self.button_since is None:
            self.button_since = self.now        # power came back under a finger
        pressed = self.button_since is not None and self.now - self.button_since >= self.values['hold_reset'] - 1e-6
        why = 'stuck' if stuck else 'hot' if self.hot_for >= THERMAL_WAIT - 1e-6 or self.held == 'hot' and hot else 'button' if pressed else None
        if why:
            self.held_until = None
            if self.held != why:
                self.held = why
                self._power_down('held_' + why)
                if why == 'button':
                    self._clear_cmos()          # the same transistor pulls the reset of the clock
        elif self.held:
            if self.held_until is None:
                self.held_until = self.now + RESET_RISE
            elif self.now >= self.held_until - 1e-6:
                was, self.held, self.held_until = self.held, None, None
                if self.mains or was != 'button':
                    self._power_up('let_go')

    def _wire(self):
        """Who sits on the bus now."""
        b, cfg = self.board, self.cfg
        if not b:
            return
        devices = {}
        if self.wiring.bus()[0] == 'ok':
            if self.talks('charger'):
                devices[CHARGER] = self.charger
            if self.talks('battery'):
                devices[BATTERY] = self.battery.device
            if self.talks('sensor'):
                self.sensor.registers.update({0: cfg['board_temp'], 1: cfg['board_temp']})
                devices[TEMPERATURE] = self.sensor
            if cfg['thermistors']:
                devices[THERMISTORS] = Device({3: cfg['thermistor_code'], 4: 0x80, 5: 0x80})
        b.peci.temperature, b.peci.silent = self.cpu_degrees, cfg['cpu_silent']
        b.smbus.devices.clear()
        b.smbus.devices.update(devices)
        for (_, address), device in devices.items():
            name = DEVICES[address]
            b.delays[address] = self.answers.get(name, {}).get('delay', 0)
            forced = self.answers.get(name, {}).get('set')
            if forced:
                b.smbus.devices[0, address] = Forced(device, forced)

    def talks(self, device):
        there = {'charger': not self.cfg['charger_silent'], 'battery': self.cfg['battery'] == 'ok',
                 'sensor': self.cfg['board_sensor'] and self._lit('5VS')}       # a switch on +5VS connects it to the bus
        return there[device] and self.wiring.reaches(device)

    # --- actions ---------------------------------------------------------------------------------------

    def do(self, action):
        """One action of a person: {'do': name, ...}. Raises BadAction before anything has changed."""
        action = normalise(action, len(self.image or b''), self.cfg['keyboard'])
        if action['do'] in RECORDED and self.player:
            if self.player['finished']:
                self.player['extended'] = True  # the run is longer than its script now
            else:
                self._leave_script()
        self._carry_out(action)

    def _carry_out(self, action):
        """A checked action. Everything that a saved run can repeat is written down."""
        name = action['do']
        if name in RECORDED and self.complete:
            self.written += weight(action)
            if self.written > MAX_ACTIONS and name != 'lost':
                self._do_lost(action)
                self.actions.append([self.ticks, dict(do='lost')])      # the mark travels with the record, whoever carries it
            else:
                self.actions.append([self.ticks, action])
        getattr(self, f'_do_{name}')(action)
        self._keep_up()
        if self.board and len(self.board.events) > 400:         # the time may stand still for long
            self._drain()

    def _do_lost(self, action):
        """The record breaks off here: what was done from now on is not in it."""
        self.complete, self.missed = False, self.ticks

    def _leave_script(self):
        """A person took over: the rest of the script and its captions no longer fit."""
        self.player.update(steps=self.player['steps'][:self.player['next']], finished=True, touched=True)

    def _do_set(self, action):
        self._change(action['values'])

    def _do_move(self, action):
        """A person drags one value: the state of the laptop changes so that it is true, and the others follow."""
        name, before = action['name'], links.aims(self)
        for _ in range(2):                      # a switch of the power may have moved after the first answer
            values = links.moved(self, name, action['value'])
            self._change({**values, 'smooth_locks': True}, name, before)
            if 'beyond' not in values:
                break

    def _do_lock(self, action):
        """The lock of one row: closed it keeps its number, open it follows the others again."""
        self._change({**links.locked(self, action['name'], action['on']), 'smooth_locks': True}, action['name'])

    def _change(self, values, hand=None, before=None):
        """New options at once. ``hand``: the row a person holds; otherwise the options themselves are what was touched."""
        before = before or links.aims(self)
        if self.gesture and self.gesture[0] != hand:
            self.gesture = None                 # something else was touched in between: this drag is over
        old, cfg, board = dict(self.cfg), self.cfg, self.board
        cfg.update(values)
        changed = {k for k in values if old[k] != cfg[k]}
        if 'charge' in values:
            cfg['beyond'] = values.get('beyond', 0.0)
            self.battery.charge = cfg['charge'] + cfg['beyond']
            self.battery.full = self.battery.charge >= 100
        if 'autostart' in values:
            self.cleared = cfg['autostart']
        if 'battery' in changed:
            self.battery.awake = 0.0
        if 'battery' in changed or any(OWN.get(name) for name in changed):
            self.turned = self.now              # its numbers have jumped: what Windows holds is from before
        self._mark({hand} if hand else changed)
        sagged = cfg['adapter'] and cfg['source_volts'] < self.values['sag'] <= old['source_volts'] and self._lit('5VS')
        self._settle()
        self._publish()
        self.pulled = dict(n=(self.pulled or {'n': 0})['n'] + 1, by=hand, rows=[n for n in links.followed(before, links.aims(self)) if n != hand])
        b = self.board
        if sagged:
            self.power.sag_until = self.now + SAG_PULSE
            self._event('sim', 'sag')
        if b is None or b is not board:
            return                              # it is dark, or a new start has already seen everything
        self._wire()
        if 'battery' in changed:
            absent = 1 if cfg['battery'] == 'none' else 0
            if b.source.get('C6') != absent:
                b.change_input('C6', absent)
        if 'lid' in changed:
            b.lid(cfg['lid'])
        for signal in ('I1', 'I2', 'I3', 'I4'):
            if 'no_' + signal in changed:
                b.fail(signal, cfg['no_' + signal])
            if 'delay_' + signal in changed:
                b.tree.times[signal] = cfg['delay_' + signal]
        b.chipset_silent = cfg['chipset_silent']
        if changed & {'r_top', 'r_bottom'} and b.adc_known:
            b.set_adc(self.adc_code)            # the voltage is new, but the firmware looked at it once, at its start

    def _do_repower(self, action):
        """All power off and on again: the controller starts from its first instruction. Changed bytes stay changed."""
        self._power_down('repower')
        self._clear_cmos()
        self._all_dark()
        self.charger = LiveCharger()
        self.power, self.whole = PowerPath(self.cfg, self.values), PowerPath.healthy(self.cfg, self.values)
        self.was_alive, self.may_start = False, self.ticks
        self._settle('repower')

    def _do_wire(self, action):
        """{'line': 'I2', 'cut', 'short', 'hang', 'mode', 'value'} (see wiring.py) or {'mend': 'all'}."""
        line = action.get('line')
        if line is None:                        # everything whole again: lines, answers and the signals that never came
            self.wiring.broken.clear()
            self.faults.clear()
            self.answers = {}
            self._do_set(dict(values={k: False for k in ('no_I1', 'no_I2', 'no_I3', 'no_I4')}))
        else:
            self.wiring.set(line, **{k: action.get(k) for k in WHOLE})
        self.marks = {k: self.marks.get(k, self.now) for k in self.wiring.broken}
        if self.board:
            self.board.rewire(line)
            self._wire()
            self._set_pressed()
            if self.board.adc_known:
                self.board.set_adc(self.adc_code)

    def _do_fault(self, action):
        """Something in the supplies breaks or is repaired: {'part': '5VSUS', 'kind': 'short'}; no kind = whole again."""
        if action['kind']:
            self.faults[action['part']] = action['kind']
        else:
            self.faults.pop(action['part'], None)
        if self.board:
            self.board.tree.update()
            self._settle()

    def _do_answer(self, action):
        """A device on the bus: {'device': 'battery', 'delay': ms, 'set': {'0D': 41}}. Empty = as it is."""
        device, delay = action['device'], action['delay']
        chosen = {int(k, 16): v for k, v in action['set'].items()}
        self.answers.pop(device, None)
        if delay or chosen:
            self.answers[device] = dict(delay=delay, set=chosen)
        self._wire()

    def _set_pressed(self):
        self.board.pressed = self.wiring.matrix({p for p, _ in self.pressed.values()})

    def _do_poke(self, action):
        """Bytes in the memory of the controller: {'address', 'bytes': [..]}, or {'undo': address}, or {'undo': 'all'}."""
        if 'undo' in action:
            what = list(self.patches) if action['undo'] == 'all' else [action['undo']]
            self.page_fits = None
            for address in what:
                if address in self.patches:
                    del self.patches[address]
                    if self.board:
                        self.board.poke(address, self.image[address])
            return
        address, values = action['address'], action['bytes']
        rom = address < RAM[0]
        self.page_fits = None if rom else self.page_fits        # the code is another one now: what was proved is not any more
        for i, value in enumerate(values):
            if rom and self.board and self._is_code(address + i):
                self.known_code[address + i] = self._starts[0]
            if rom:
                self.patches[address + i] = value
                if value == self.image[address + i]:
                    del self.patches[address + i]
            if self.board:
                self.board.poke(address + i, value)

    def _do_rewind(self, action):
        """Back in time: the same run again from its start, but stopping earlier. What followed stays ahead until a person acts."""
        goal = max(0, self.ticks - round(action['seconds'] / TICK))
        if goal == self.ticks:
            self.paused, self.pause_reason, self.left, self.goal = True, 'rewound', 0.0, None      # stop here, wherever it was going
            return
        if self.missed is not None and goal >= self.missed:
            raise BadAction('rewind_lost', round(self.missed * TICK, 1))        # what happened there was not written down
        player = self.player
        if player and not player.get('touched') and not player.get('extended'):
            self._play(player['id'], dict(self.initial), player['steps'], player['length'])
        else:
            steps = [(tick, a, None) for tick, a in self.actions]
            self._play('rewound', dict(self.initial), steps, steps[-1][0] if steps else 0)
        self.goal = goal
        self._reached()

    def _reached(self):
        if self.goal is not None and self.ticks >= self.goal:
            self.goal, self.paused, self.pause_reason, self.left = None, True, 'rewound', 0.0

    def _do_raw(self, action):
        """Which raw streams are watched; empty = the log costs nothing."""
        self.raw_streams, self.raw_rests, self.raw_asked = tuple(action['streams']), False, True
        if action['clear']:
            self.raw.clear()
            self.raw_noise.clear()
            self.raw_beats.clear()
        self._watch_raw()

    def rest_raw(self, on):
        """The raw log steps aside or comes back; which streams were chosen is remembered."""
        self.raw_rests = on
        self._watch_raw()

    def _watch_raw(self):
        if self.board:
            self.board.raw_streams = () if self.raw_rests else self.raw_streams
            self.board.raw = [] if self.board.raw_streams else None

    def raw_rows(self, since=-1, everything=False):
        """Raw lines newer than number ``since``, in the order in which they happened. -> rows, how many were left out.

        A transfer gets its line only when it is over, but its time is the time of its beginning; so the numbers do not follow
        the clock and the lines are put in order here.
        """
        streams, count = {}, 0
        for row in (r for queue in (self.raw, self.raw_beats, self.raw_noise) for r in queue if r[0] > since):
            streams.setdefault(row[2], []).append(row)
            count += 1
        out = [r for name, rows in streams.items() for r in (rows if everything else rows[-SHARE.get(name, 1500):])]     # nobody pushes the others out
        return sorted(out, key=lambda r: (r[1], r[0])), count - len(out)

    @property
    def raw_kept(self):
        return len(self.raw) + len(self.raw_beats) + len(self.raw_noise)

    def _do_power(self, action):
        """Button: {'down': true/false} or {'seconds': 0.2}."""
        if 'seconds' in action:
            self._button(True)
            self.releases['power'] = self.ticks + max(5, round(action['seconds'] / TICK))
        elif action['down']:
            self.releases.pop('power', None)
            self._button(True)
        elif self.button_since is not None and self.now - self.button_since < SHORTEST - 1e-6:
            self.releases['power'] = self.ticks + round((SHORTEST - self.now + self.button_since) / TICK)   # a click is a real press too
        else:
            self._button(False)

    def _button(self, down):
        self.button_down, self.button_since = down, self.now if down else None
        if self.asleep and down:
            self.asleep = False
            self._event('sim', 'woken')
        if self.board is None:
            if down and self.image and self.fed and not self.crash:
                self._power_up('button')        # the button brings the controller's supply back
                self.button_due = self.ticks + round(0.4 / TICK)
        elif self.button_due is None:
            self.board.button(down)

    def _do_key(self, action):
        name = action['name']
        position = LAYOUTS[self.cfg['keyboard']][name]
        if 'down' not in action:
            self._press(name, position)
            self.releases[name] = self.ticks + 6
        elif action['down']:
            self._press(name, position)
        elif name in self.pressed:
            self.releases[name] = max(self.ticks, self.pressed[name][1] + 6)

    def _press(self, name, position):
        if self.board is None or name in self.pressed:
            return
        self.pressed[name] = (position, self.ticks)
        self._set_pressed()
        table = self.image_info['addresses']['key_table'] if self.image_info else None
        at = None if table is None else table + 16 * position[1] + position[0]          # the place of this key in the firmware, and what stands there now
        self.keys.append(dict(t=self.now, key=name, kso=position[0], ksi=position[1], codes=[], names=[], told=False, at=at, byte=None if at is None else self.board.mem[at]))
        if self.asleep:
            self.asleep = False
            self._event('sim', 'woken')

    def _release(self, name):
        if name == 'power':
            self._button(False)
        elif self.pressed.pop(name, None) and self.board:
            self._set_pressed()

    def _do_type(self, action):
        self.decoder.text = ''
        self.keys.clear()

    def _do_os(self, action):
        what, b = action['what'], self.board
        if not b or not b.reset_line:
            return
        if what in ('sleep', 'wake'):
            self.asleep = what == 'sleep'
        elif what == 'shutdown':
            self.asleep = False
            b.shut_down()
        else:
            b.restart()
        self._event('sim', what)

    def _do_restart(self, action):
        self.player = None
        self.restart()

    def _do_reset(self, action):
        """Everything back to the start, with these options."""
        self._begin({**self.defaults, 'keyboard': self.cfg['keyboard'], **action['values']})

    def _begin(self, options):
        self.player, self.paused, self.pause_reason, self.breakpoint = None, False, None, None
        self.cfg.update(options)
        self.restart()

    def _do_speed(self, action):
        self.speed = action['value']
        self.raw_asked = False
        self.rest_raw(False)                    # another speed is another try

    def _do_pause(self, action):
        self.paused = action['on']
        self.pause_reason = None

    def _do_journal(self, action):
        self.journal = action['on']
        if self.board:
            self.board.journal = self.journal

    # --- scenarios ----------------------------------------------------------------------------------------

    def _do_scenario(self, action):
        scenario = SCENARIOS[action['id']]
        if scenario is None:
            found = self.image_info and self.image_info['first']
            if not found or not found['ok']:
                raise BadAction('no_table', '')
            scenario = first.script(found)
        options = {**self.defaults, 'autostart': False, 'keyboard': self.cfg['keyboard'], **scenario['options']}      # there a hand presses the button
        steps = [(round(at / TICK), a and normalise(a, len(self.image or b''), options['keyboard']), caption) for at, a, caption in scenario['steps']]
        self._play(action['id'], options, steps, round(scenario['length'] / TICK))

    def _do_replay(self, action):
        """A saved run: its own options and nothing of the present ones, then its actions at their ticks."""
        steps = [(tick, a, None) for tick, a in action['actions']]
        self._play('replay', action['options'], steps, steps[-1][0] if steps else 0)

    def _play(self, name, options, steps, length):
        """``steps``: (tick, action, caption), already checked."""
        self._begin(options)
        self.player = dict(id=name, steps=steps, next=0, length=length, caption=None, done=[], finished=False)
        self._play_steps()

    def _play_steps(self):
        p = self.player
        while p and p['next'] < len(p['steps']) and p['steps'][p['next']][0] <= self.ticks:
            tick, action, caption = p['steps'][p['next']]
            p['next'] += 1
            if caption:
                p['caption'] = self._caption(caption)
                p['done'].append([tick * TICK, p['caption']])
            if action:
                self._carry_out(action)
        if p and self.ticks >= p['length'] and p['next'] >= len(p['steps']):
            p['finished'] = True

    def _caption(self, code):
        """Some builds behave otherwise, and then the words are other too: 'keys@X415EA'."""
        info = self.image_info or {}
        for build in ((info.get('version') or '').split('.', 1)[-1], info.get('model')):
            if f'{code}@{build}' in BUILDS:
                return f'{code}@{build}'
        return code

    def repro(self):
        """Everything another person needs for the same run, except the firmware and the numbers of the board: only their fingerprints."""
        return dict(format=FORMAT, sha256=self.image_info['sha256'] if self.image_info else None,
                    version=self.image_info['version'] if self.image_info else None, board=self.values.fingerprint,
                    options={k: v for k, v in self.initial.items() if v != DEFAULTS[k] or k == 'keyboard' or k in BEFORE or k in self.values.defaults},
                    actions=self.actions, seconds=round(self.now, 2), complete=self.complete)

    # --- time ------------------------------------------------------------------------------------------------

    def advance(self, seconds):
        """Move the model by whole ticks; the remainder waits for the next call. -> ticks done."""
        self.left += seconds
        done = 0
        self._reached()
        while self.left >= TICK - 1e-9 and not self.paused:
            self.left -= TICK
            self._tick()
            done += 1
            self._reached()
        if self.paused:
            self.left = 0.0
        return done

    def _open(self):
        """What falls on the beginning of a tick: once, and the same for a run and for a debugger."""
        if self.opened == self.ticks:
            return
        self.opened = self.ticks
        for name in [n for n, due in self.releases.items() if due <= self.ticks]:
            del self.releases[name]
            self._release(name)
        if self.button_due is not None and self.ticks >= self.button_due and self.board:
            if self.board.source.get('B3', 1):
                self.board.button(True)
                self.button_due = self.ticks + 10
            else:
                self.button_due = None
                if not self.button_down:
                    self.board.button(False)
        if self.board:
            board = self.board
            try:
                self._computer(board)
            except Exception as error:
                self._crashed(error, board.pc)

    def _tick(self):
        self._open()
        board = self.board
        if board:
            target = self.now - self.offset + TICK
            try:
                left = target - board.time
                if left > 0 and board.run(seconds=left, stop_at=self.breakpoint) and self.breakpoint is not None:
                    self.paused, self.pause_reason = True, 'breakpoint'
                    self._drain()
                    return
            except Exception as error:
                self._crashed(error, board.pc)
        self._border()

    def _border(self):
        """Everything that happens around the controller at the end of a tick, however the tick was walked through."""
        self.ticks += 1
        self._drain()
        if self.board and self.board.hanging and self.ticks % 4 == 0:
            self.board.bounce()
        if self.windows:
            self.windows.tick(self.now)
            self._judge()
        self._physics()
        self._standby()
        self._guards()
        self._keep_up()
        self._fan()
        self._warm()
        self._watch_stage()
        if self.now >= self.history_next:
            self._remember()
        self._play_steps()              # at the border of the tick, exactly where a person's action falls

    def _crashed(self, error, address):
        kind = ('unknown_instruction' if isinstance(error, nds32.UnknownInstruction) else
                'stopped' if isinstance(error, (EmulatorStop, FirmwareError)) else 'error')
        self.crash = dict(kind=kind, text=f'{error}' or type(error).__name__, type=type(error).__name__, address=address, t=self.now)
        self.dead = self.board
        self.board = None
        self._event('sim', 'crash')

    def _computer(self, board):
        """The PC side of the keyboard port. A model: the delays are assumed."""
        if board.reset_line and not self.last_reset:
            self.pc = self.cfg['computer'], self.cfg['acpi']            # changed later, it counts from the next start
        if board.reset_line and not self.last_reset and not self.pc_dead and self.pc[0] != 'none':
            queue = [(0.6, 'cmd', 0x60), (0.6, 'data', 0x47), (0.6, 'data', 0xF4)]
            if self.pc[0] == 'windows':
                queue.append((8.0, 'report', 0x93))
                if self.pc[1] and page_found(bytes(self.image)):
                    queue.append((AFTER_BOOT, 'acpi', 0))
            self.pc_queue = [(self.ticks + round(at / TICK), kind, value) for at, kind, value in queue]
            if self.cleared:
                self.cleared = False            # the BIOS has run; when exactly it writes this is not known
                self._event('sim', 'cmos_set')
        self.last_reset = board.reset_line
        if self.pc_queue and self.pc_queue[0][0] <= self.ticks:
            _, kind, value = self.pc_queue.pop(0)
            if kind == 'report':
                board.host_reports(value, 0)
                self._event('sim', 'ready')
            elif kind == 'acpi':
                self.windows = Windows(board, self.windows_log, self.now)
            else:
                board.host_writes(value, kind == 'cmd')

    def _computer_off(self):
        """Its session ends at once with the reset, not at the next look."""
        self.pc_queue, self.windows, self.last_reset, self.pc = [], None, 0, None
        self.pc_dead = self.asleep = False
        if self.board:
            self.board.talk = None

    def _starved(self):
        """The supplies have moved. Without memory or core the computer is dead in that moment, and only a reset starts it again."""
        if self.board.reset_line and not self.pc_dead and not (self.memory_fed and self._lit('CORE')):
            self.pc_queue, self.windows, self.board.talk = [], None, None
            self.pc_dead = True

    @property
    def memory_fed(self):
        """The memory has all its supplies."""
        return self._lit(*MEMORY)

    @property
    def works(self):
        """The computer really runs: the reset is released, the memory is fed and the processor has not lost it since."""
        return self.running and not self.pc_dead

    @property
    def light(self):
        """The backlight: the controller allows it, and it has its own supply."""
        return bool(self.board and self.far('H7') and self.board.at_board('E0') and self.fed)

    def _publish(self):
        """The battery renews the numbers in its registers."""
        self.battery.publish()
        self.filled.append(max(self.now, self.offset + self.board.time) if self.board else self.now)       # the controller may have run a little ahead and read the old ones

    def _origin(self, name):
        """When the battery measured the number that Windows has: by its latest answer equal to it, up to the reading. None = never."""
        value, read = self.windows.page[name], self.windows.read_at
        return max((filled for at, filled, word in self.heard.get(FROM_BATTERY[name], ()) if at <= read and (word == value or name == 'state')), default=None)

    def _ages(self, page):
        """Name -> [seconds since the battery measured this number, is it old or from before the last turn]."""
        out = {}
        for name in FROM_BATTERY:
            if name in page and page.get('plugged', 0) & 2:
                at = self._origin(name)
                out[name] = [None if at is None else round(self.now - at, 1),
                             at is None or name not in CONSTANT and (self.now - at > OLD or at < self.turned)]
        return out

    @property
    def known(self):
        """The addresses of this build were read by a person, and its code is as it was."""
        return bool(self.image_info and self.image_info['known'] and not self.patches)

    def _judge(self):
        """A place in the code can look right and be another one. Windows has just read the page: does it repeat the battery?"""
        page, read = self.windows.page, self.windows.read_at
        if read != self.now or not page['plugged'] & 2:
            return
        fits, numbers = {}, {name: cell for name, cell in FROM_BATTERY.items() if name != 'state'}
        for name, cell in numbers.items():
            answers = [(at, word) for at, _, word in self.heard.get(cell, ()) if at <= read]
            due = [at for at, _ in answers if at <= read - SETTLED][-1:]        # this one must have reached the page, or a later one
            if any(word == page[name] and at >= (due or [0.0])[0] for at, word in answers):
                fits[name] = True
            elif due:
                fits[name] = False
        if False in fits.values():
            self.page_fits = False
        elif len(fits) == len(numbers):
            self.page_fits = True

    def _watts(self, b):
        """-> (watts, None), or (None, why they are not shown). In a new build the number must agree with what the firmware did."""
        watts = b.found('adapter_watts') if b else None
        if watts is None or self.known:
            return watts, None
        if 0x3F not in self.charger.ordered:
            return None, 'unproved'
        amperes = watts / NOMINAL_VOLTS
        fits = RATED[0] * amperes <= self.charger.registers[0x3F] / 1000 <= RATED[1] * amperes
        return (watts, None) if fits else (None, 'differs')

    def _windows_state(self):
        """What Windows knows now: the last page it has read and the events that reached it."""
        known = self.image and page_found(bytes(self.image))
        state = 'on' if self.windows else 'unchecked' if self.image and not known else 'off' if not self.running else 'dead' if not self.works else 'loading' if self.pc == ('windows', True) else 'none'
        if self.windows and not self.known and not self.page_fits:
            state = 'unproved' if self.page_fits is None else 'differs'
        page = dict(self.windows.page) if state == 'on' else {}
        later = self.pc is not None and self.pc != (self.cfg['computer'], self.cfg['acpi'])
        return dict(state=state, page=page, ages=self._ages(page), ends=[n for n in ('current',) if page.get(n) in ENDS], later=later, read=self.windows and self.windows.read_at, log=list(self.windows_log)[-12:],
                    places={name: [NUMBER, at, PAGE + at, size] for name, (at, size) in CELLS.items()})

    def _standby(self):
        """Without the adapter the firmware lets its own supply go: B4 low, all rails off."""
        b = self.board
        if not b:
            return
        if not self.power.told and not self.button_down and self.button_due is None \
                and not any(b.output(p) for p in ('B4', 'E0', 'E3', 'E4', 'E5')):
            self.no_reason += TICK
            if self.no_reason >= STANDBY_LOST:
                self._power_down('standby_lost')
        else:
            self.no_reason = 0.0

    # --- physics, all of it a model ------------------------------------------------------------------------------

    def far(self, pin):
        """Level of an output line at the board, not at the pin."""
        b = self.board
        return b.far.get(pin, b.output(pin)) if pin in self.wiring.broken else b.output(pin)

    @property
    def running(self):
        return bool(self.board and self.board.reset_line)

    @property
    def consumption(self):
        """Watts taken from the bus. Whoever has no supply takes nothing."""
        if not self.board:
            return 0.03 if self.fed else 0.0
        if not self.running:
            return 0.3
        if self.asleep:
            return 1.5
        rest = self.cfg['rest_watts'] if self._lit('5VS') or self._lit('3VS') else 0.0
        return max(0.3, rest + (self.cpu_draw if self._lit('CORE') else 0.0))

    def _physics(self):
        self.power.kicked = self.now if self.charger.kicked else self.power.kicked
        self.charger.kicked = False
        self.battery.tick(TICK, self.cfg['battery'] == 'ok' and self.board is not None)     # the tick went by with the old answer
        self._settle(seconds=TICK)              # and the new one is about the charge that is left
        if self.ticks % 25 == 0:
            self._publish()

    @property
    def charging(self):
        """Current really goes into the battery."""
        return self.battery.current > 20

    @property
    def allowed(self):
        """The firmware has allowed the charge and there is a battery to take it."""
        return self.power.allowed(self.now, self.battery, self.charger.registers)

    @property
    def throttle(self):
        """Requests that reach the processor. Every switch on their way lives on +5VS."""
        if not self._lit('5VS'):
            return []
        return self.power.prochot + (['SAG'] if self.now < self.power.sag_until else [])

    # --- what a person set and who has noticed it -------------------------------------------------------------

    @property
    def cpu_degrees(self):
        return round(self.heat) if self.cfg['heat_from_load'] else self.cfg['cpu_temp']

    @property
    def _degrees_per_watt(self):
        return 2.2 * (1.6 - 0.9 * min(1.0, self.fan / 3000))

    @property
    def cpu_draw(self):
        """Watts the processor takes. At its limit it slows down until it no longer gets hotter; the firmware is not asked.

        A temperature that is locked says nothing about the watts, so then it takes what a person has chosen.
        """
        watts = self.cfg['cpu_watts']
        if self.cfg['heat_from_load'] and self.heat >= links.THROTTLE:
            return min(watts, (links.THROTTLE - ROOM) / self._degrees_per_watt)
        return watts

    @property
    def heat_goal(self):
        """Degrees at which the processor will stay with these watts and this fan."""
        return min(links.THROTTLE, self._unchecked)

    @property
    def _unchecked(self):
        """The same, if it did not slow down."""
        return ROOM + self._degrees_per_watt * (self.cfg['cpu_watts'] if self.running and not self.asleep else 0.5)

    def _warm(self):
        """Watts of the processor make it hot, unless its temperature is locked. Simple and assumed."""
        if not self.cfg['heat_from_load']:
            self.heat = float(self.cfg['cpu_temp'])
            if self.heat >= THERMTRIP and self.running and self._lit('CORE'):
                self.board.note('chipset', 'thermal trip')      # neither the firmware nor Windows is asked
                self.board.shut_down()
            return
        if self.heat < links.THROTTLE:
            self.heat = min(links.THROTTLE, self.heat + (self._unchecked - self.heat) * TICK / 12)
        else:
            self.heat += (self.heat_goal - self.heat) * TICK / 12
        if self.board and self.ticks % 25 == 0:
            self.board.peci.temperature = self.cpu_degrees

    def _mark(self, changed):
        """From here on we write down what the firmware did after this value was changed."""
        for name in sorted(changed & set(OWN)):
            self.noticed.pop(name, None)
            self.noticed[name] = dict(t=self.now, words=[], pins=[], read=False, duty=self.board.peci.duty if self.board else 0)

    def _latest(self, at):
        """The values changed last, while their ten seconds run."""
        if self.noticed:
            begun = max(seen['t'] for seen in self.noticed.values())
            if begun - 1e-6 <= at <= begun + WATCHED:
                return [(name, seen) for name, seen in self.noticed.items() if seen['t'] == begun]
        return []

    def _noticed(self):
        b, out = self.board, {}
        for name, seen in self.noticed.items():
            item = dict(seen, age=round(self.now - seen['t'], 1), duty_now=b.peci.duty if b else 0)
            if name == 'cpu_temp' and b:
                item['read'] = b.peci.asked + self.offset > seen['t']
            out[name] = item
        return out

    def _fan(self):
        peci = self.board.peci if self.board else None
        if not self._lit('5VS'):                # nothing drives it: it only runs down
            self.fan_real, self.running_since = False, self.now
            self.fan -= self.fan * TICK / 1.5
            self.fan = self.fan if self.fan > 30 else 0.0
            if peci:
                peci.speed = 0.0
            return
        self.fan_real = bool(peci and peci.followed and self.running)
        if not self.running:
            self.running_since = self.now
        if self.fan_real:                       # the firmware measures and drives it by itself
            target = 0 if self.cfg['finger_on_fan'] else FULL_SPEED * peci.duty / 255
            self.fan += (target - self.fan) * min(1.0, TICK / (0.3 if self.cfg['finger_on_fan'] else 1.5))
        else:
            self._fan_as_recorded(self.running and self.now - self.running_since > 4)     # first let the firmware ask
        if peci:
            peci.speed = self.fan if self._lit('3VS') else 0.0          # its pulses need the pull-up to +3VS

    def _fan_as_recorded(self, turned_on):
        hot = turned_on and not self.asleep
        warm = self.cpu_degrees if self.cfg['smooth_locks'] else self.cfg['cpu_temp']        # untouched: as on the recorded day
        self.fan_on = hot and (warm >= 48 or self.fan_on and warm >= 42)
        held = self.cfg['finger_on_fan']
        if self.fan_held and not held:
            self.fan_time = 0.0
        if held and self.fan_on:
            target, rate = 0, 6000
        elif not self.fan_on:
            target, rate, self.fan_time = 0, 900, 99.0
        elif self.fan_time < 3:                                     # after the finger: above the usual speed
            target, rate = FAN['peak'], 1300
        elif self.fan_time < 3 + FAN['fall']:
            target, rate = FAN['peak'] - (FAN['peak'] - FAN['after']) * (self.fan_time - 3) / FAN['fall'], 900
        else:
            target, rate = FAN['steady'], FAN['steady'] / FAN['spin_up']
        self.fan_time += TICK
        self.fan_held = held
        step = rate * TICK
        self.fan += max(-step, min(step, target - self.fan))

    def _remember(self):
        self.history_next = self.now + self.history_step
        limit = self.charger.registers.get(0x14, 0) if self.allowed else 0
        self.history.append([round(self.now, 2), round(self.battery.charge, 2), self.battery.millivolts, round(self.battery.current), limit])
        if len(self.history) >= 720:
            self.history = self.history[::2]
            self.history_step *= 2

    # --- what happened -----------------------------------------------------------------------------------------------

    def _event(self, kind, what, **more):
        self.events.append(dict(t=self.now, kind=kind, what=what, n=self.told, **more))
        self.told += 1

    def _drain(self):
        """Take what the board wrote down, and keep the board's own lists short."""
        b = self.board
        if not b:
            return
        log, ready = b.smbus.log, 0
        while ready < len(log) and log[ready].time < b.time - 0.03:
            ready += 1
        for transfer in log[:ready]:
            self._transfer(transfer)
        del log[:ready]
        for (t, kind, *rest), (site, chain) in zip(b.events, b.site_of):
            at = self.offset + t
            if kind in ('output', 'input'):
                self.events.append(dict(t=at, kind=kind, what=rest[0], level=rest[1], site=site, chain=chain, n=self.told))
                for _, seen in self._latest(at) if kind == 'output' and rest[0] not in ('A1', 'A2') else ():       # lights, they are seen anyway
                    seen['pins'] = (seen['pins'] + [[rest[0], rest[1]]])[:8]
            elif kind == 'to host':
                self._byte(at, rest[0], site)
                continue
            else:
                self.events.append(dict(t=at, kind=kind, what=' '.join(map(str, rest)), site=site, chain=chain, n=self.told))
            self.told += 1
        b.events.clear()
        b.site_of.clear()
        b.host_bytes.clear()
        if b.raw:
            for t, name, text, site in b.raw:
                self._raw_line(self.offset + t, name, text, site)
            b.raw.clear()
        if b.waits:
            self.waits = (self.waits + [(self.offset + w[0], *w[1:]) for w in b.waits])[-20:]
            b.waits.clear()

    def _transfer(self, t):
        d = describe(t)
        entry = dict(t=round(self.offset + t.time, 5), n=self.told, bytes=bytes_text(t), count=1,
                     site=getattr(t, 'site', None), chain=getattr(t, 'chain', []), **d)
        self.told += 1
        for name, seen in self._latest(entry['t']):
            if d['who'] == 'charger' and d['kind'] == 'W' and d['word'] is not None:
                seen['words'] = (seen['words'] + [f"{d['reg']:02X}={d['word']:04X}"])[:8]
        for name, seen in self.noticed.items() if d['who'] == 'battery' and d['kind'] == 'R' else ():       # asked is asked, whatever was touched since
            if d['reg'] == OWN[name] and seen['t'] - 1e-6 <= entry['t'] <= seen['t'] + WATCHED:
                seen['read'] = True
        if d['who'] == 'battery' and d['kind'] == 'R':
            at = self.offset + t.time
            filled = max((f for f in self.filled if f <= at), default=self.filled[0])
            self.heard.setdefault(d['reg'], collections.deque(maxlen=60)).append((at, filled, d['word']))
        if 'bus' in self.raw_streams and not self.raw_rests:
            self._raw_line(entry['t'], 'bus', raw_bytes(t), entry['site'])
        stream = d['who'] if d['who'] in ('charger', 'battery') else 'sensors'
        for name in ('all', stream):
            queue = self.streams[name]
            last = queue[-1] if queue else None
            if last and d['kind'] == 'N' and last['kind'] == 'N' and last['adr'] == d['adr']:
                queue[-1] = dict(last, count=last['count'] + 1, last=entry['t'])
            else:
                queue.append(entry)

    def _raw_line(self, at, name, text, site):
        queue = {'registers': self.raw_noise, 'interrupts': self.raw_beats}.get(name, self.raw)
        if queue is not self.raw_noise and len(queue) == queue.maxlen:
            self.raw_lost += 1
        queue.append((self.raw_number, round(at, 6), name, text, site))
        self.raw_number += 1

    def _byte(self, at, value, site):
        key = self.keys[-1] if self.keys else None
        done = self.decoder.feed(value)
        if key:
            key['codes'].append(value)
            key['site'] = site
        if done and key:
            key['names'].append([done[0], done[1]])

    # --- under the hood ---------------------------------------------------------------------------------------------------

    def _do_breakpoint(self, action):
        self.breakpoint = action['address']
        self._apply_breakpoint()

    def _apply_breakpoint(self):
        b = self.board
        if b:
            for address in [a for a, hook in b.pc_hooks.items() if hook is _nothing]:
                del b.pc_hooks[address]
            if self.breakpoint is not None:
                b.pc_hooks.setdefault(self.breakpoint, _nothing)
            b.blocks.clear()

    def _do_step(self, action):
        """One instruction, or until the firmware touches a pin, the bus or the PC port."""
        self.paused, self.pause_reason = True, 'step'
        b = self.board
        if not b:
            return
        until, end = action['until'] == 'access', self.now + 2.0
        while self.board is b and not self.crash:
            self._open()
            if self.board is not b:
                break
            left = self.now - self.offset + TICK - b.time
            try:
                if left > 0:
                    b.step(until_access=until, seconds=left)
            except Exception as error:
                self._crashed(error, b.pc)
                break
            crossed = False
            while self.board is b and b.time >= self.now - self.offset + TICK - 2e-6:
                self._open()                    # the rest of the world does not wait for a debugger
                self._border()
                crossed = True
            if not until or not crossed or self.now >= end:
                break
        # the newest transfer may still be on the wire: it appears a few instructions later
        self._drain()

    def disassemble(self, address, before=12, after=26):
        """Listing around an address, read from the image the person loaded."""
        b = self.board or getattr(self, 'dead', None)
        if not self.image or b is None:
            return []
        read = b.mem.__getitem__
        start = self._listing_start(b, read, address, before * 4)
        lines, pc = [], start
        while len(lines) < before + after + 14:
            try:
                ins = nds32.decode(read, pc)
                size, text = ins.size, ins.text
            except (nds32.UnknownInstruction, IndexError):
                size, text = 2, '?'
            lines.append(dict(a=pc, raw=' '.join(f'{read(pc + i):02X}' for i in range(size)), text=text))
            pc += size
            if pc > address + after * 3:
                break
        at = next((i for i, line in enumerate(lines) if line['a'] == address), 0)
        return lines[max(0, at - before):at + after]

    def _listing_start(self, b, read, address, back):
        """Instructions are 2 or 4 bytes long, so walk from a place that surely starts one."""
        known = [a for a in b.blocks if address - 2 * back <= a <= address]
        for start in sorted(known) + list(range(max(0, address - back) & ~1, address, 2)):
            pc = start
            while pc < address:
                try:
                    pc += nds32.decode(read, pc).size
                except (nds32.UnknownInstruction, IndexError):
                    break
            if pc == address:
                return start
        return address

    def hood(self, address=None):
        b = self.board or getattr(self, 'dead', None)
        if b is None:
            return None
        look = b.pc if address is None else address
        return dict(pc=b.pc, look=look, registers=[[n, v] for n, v in zip(nds32.REGISTER_NAMES, b.R)], psw=b.SR[0x80],
                    executed=self.executed, blocks=len(b.blocks), interrupts=b.interrupts, sleeping=b.sleeping,
                    stray=sum(b.stray_accesses.values()), unmodelled=self._unmodelled(b), breakpoint=self.breakpoint, journal=self.journal,
                    listing=self.disassemble(look), region=self._region(b))

    @staticmethod
    def _region(b):
        return dict(stack=b.R[31])

    def _unmodelled(self, b):
        total = self.unmodelled + b.unmodelled
        return dict(total=sum(total.values()), places=len(total), top=total.most_common(8))

    def memory(self, address, count):
        """Bytes as they are now: firmware from 0, RAM from 80000."""
        b = self.board or getattr(self, 'dead', None)
        source = b.mem if b else self.image or b''
        return list(source[address:address + count])

    def find(self, pattern, start=0, ram=False):
        """Next place of these bytes, wrapping round. -> address or None."""
        b = self.board or getattr(self, 'dead', None)
        if not pattern or b is None:
            return None
        low, high = RAM if ram else (0, len(self.image))
        at = b.mem.find(pattern, max(low, start), high)
        if at < 0:
            at = b.mem.find(pattern, low, high)
        return at if at >= 0 else None

    def _rails_state(self):
        """Every supply and line a multimeter can touch: what is there and what a whole board would have at the same commands."""
        b, volts = self.board, self.values.table('v_')
        pulls = {name: LINES[name][1] for name in ('E0', 'E1', 'E2', 'E3', 'E4', 'E5')}
        if b:
            lines = {**{p: b.at_board(p) for p in (*pulls, 'H3', 'H5', 'H6', 'S3', 'S4')}}
            nets = {}
            for n in ('I1', 'I2', 'I3', 'I4'):
                nets.update({n: b.net(n), n + '_end': b.given(n), n + '_wire': b.one_wire(n), n + '_short': b.forced(n)})
            on, latched = b.tree.on, sorted(b.tree.latched)
            meant = {**{p: b.output(p) if p in b.driven else pulls.get(p, 0) for p in (*pulls, 'H3', 'H5', 'H6')}, 'S3': b._s3, 'S4': b._s4}
        else:
            lines = meant = dict.fromkeys(pulls, 0)
            on, nets, latched = solve({}), {}, []
        now = meter(on, lines, nets, volts, ('1V2', 'VTT') if b and lines['E2'] is None else (), pulled=self.faults.get('I2') != 'pull')
        should = meter(solve(meant), meant, {}, volts)
        return dict(shorts={n: nets.get(n + '_short') for n in ('I1', 'I2', 'I3', 'I4')}, wires={n: nets.get(n + '_wire', (n,)) for n in ('I1', 'I2', 'I3', 'I4')}, points={n: [now[n], should[n]] for n in now}, on=[n for n in on if nets.get(n, on[n])], latched=latched, faults=dict(self.faults),
                    held=[d for d in DIODES if d not in nets.get('I2_wire', ()) and not (lines.get('S3') if d == 'S3' else nets.get(d, on.get(d)))] if b else [], alive=bool(b))

    def _power_state(self):
        p, battery = self.power, self.battery
        now, whole = p.pins(battery, self.charger.registers), self.whole.pins(battery, self.charger.registers)
        now['AC_IN'] = 3.3 if self.fed and self._adapter_line() else 0.0
        return dict(source=self.source, steady=p.steady, volts=p.volts, sensed_battery=round(p.sensed_battery * self.cfg['shunt_bat_r'] / 10), input=round(p.flow.input), sensed_input=round(p.sensed_input * self.cfg['shunt_in_r'] / 10),
                    battery=round(battery.current), helping=p.flow.helping, prochot=p.prochot, throttle=self.throttle, path=p.flow.path,
                    trips=p.trips, watts=round(self.consumption, 1), guards=sorted(battery.guards), cells=list(battery.cells),
                    told=battery.device.registers[0x0A], cpu=self.cpu_degrees, latched=p.latched, tries=p.tries,
                    pins={n: [x, whole[n]] for n, x in now.items()},
                    drop_input=round(p.flow.input * self.cfg['shunt_in_r'] / 1000, 1),
                    drop_battery=round(battery.current * self.cfg['shunt_bat_r'] / 1000, 1))

    def _adapter_line(self):
        """Level of the line "adapter present" at the board. The switch behind ACOK is only one of those who hold it."""
        if self.board:
            return self.board.net('B0')
        return self.wiring.level('B0', lambda line: self.wiring.signal(line, 1 - self.power.told, 0.0, self.now, 0.0))

    def _charger_state(self):
        """ok, silent, nobody asks (the controller is off), or no power at all."""
        if not self.fed:
            return 'no_power'
        if not self.board:
            return 'not_asked'
        return 'ok' if self.talks('charger') and self.wiring.bus()[0] == 'ok' else 'silent'

    def wires(self):
        """Changed lines and what that does to the levels at both ends."""
        b, out = self.board, []
        for line, w in self.wiring.broken.items():
            kind = LINES[line][0]
            item = dict(line=line, kind=kind, since=round(self.marks.get(line, 0), 1), **w)
            if b and kind == 'in':
                item.update(pin=b.inputs.get((ord(line[0]) - 65, int(line[1])), 1), far=b.net(line), hangs=line in b.hanging)
            elif b and kind == 'out':
                far = self.far(line)
                shorted = w['short'] in ('gnd', 'vcc') and w['cut'] != 'pin'
                item.update(pin=int(w['short'] == 'vcc') if shorted else b.output(line), command=b.output(line), far=far, fight=self.wiring.fight(line, b.output(line)),
                            hangs=LINES[line][1] is None and w['cut'] == 'pin' and w['short'] is None)
            elif kind == 'bus':
                state, scl, sda = self.wiring.bus()
                item.update(bus=state, scl=scl, sda=sda, hangs=w['cut'] == 'pin')
            elif kind in ('adc', 'part'):
                item.update(code=self.adc_code, hangs=line == 'ADC' and w['cut'] is not None)
            out.append(item)
        return out

    def _muted(self):
        """Keys that a cut or a short has spoiled: key -> ['dead' | 'joined', the line that does it].

        'dead': the controller sees nothing new when it is pressed; 'joined': it sees more places than this one.
        """
        broken = [line for line in self.wiring.broken if line.startswith('KS')]
        if not broken:
            return {}
        always, out = self.wiring.matrix(()), {}
        for name, place in LAYOUTS[self.cfg['keyboard']].items():
            seen = self.wiring.matrix({place}) - always
            if seen != {place}:
                own = [f'KSO{place[0]}', f'KSI{place[1]}']
                out[name] = ['joined' if seen else 'dead', next((x for x in own if x in broken), next((x for x in broken if set(self.wiring.group(x)) & set(own)), broken[0]))]
        return out

    def patch_list(self):
        """Changed bytes with the instruction there before and after."""
        out = []
        for address, value in sorted(self.patches.items()):
            out.append(dict(address=address, old=self.image[address], new=value))
            if self.board and self._is_code(address):
                start = next(a for a in self._starts if a <= address < a + 4)
                out[-1].update(at=start, before=_text(self.image, start), after=_text(self.board.mem, start))
        return out

    def _is_code(self, address):
        """Has the firmware executed the instruction with this byte? Only then its borders are known."""
        self._starts = []
        b = self.board
        for blocks in (b.blocks, b.single):
            for start, (_, count) in blocks.items():
                if start <= address < start + 4 * count:
                    pc = start
                    for _ in range(count):
                        size = nds32.decode(b.mem.__getitem__, pc).size
                        if pc <= address < pc + size:
                            self._starts = [pc]
                            return True
                        pc += size
        if address in self.known_code:
            self._starts = [self.known_code[address]]
        return bool(self._starts)

    @property
    def executed(self):
        return self.executed_before + (self.board.executed if self.board else 0)

    # --- the answer for a page -----------------------------------------------------------------------------------------------

    def status(self):
        """Where the laptop is: a code; the words live in the strings."""
        b = self.board
        if not self.image:
            return dict(code='no_image')
        if self.crash:
            return dict(code='crash')
        if not b:
            return dict(code='no_power' if not self.fed else 'held_' + self.held if self.held else 'released')
        state, stage = b.found('power_state'), b.found('stage_code')
        if state is None:
            code = 'on' if self.running else 'unknown'
        elif state == 0 and b.reset_line:
            code = 'no_memory' if not self.works else 'asleep' if self.asleep else 'on'
        elif state == 0 and b.output('E0') and not stage in STAGES:
            code = 'reset_held'                 # the firmware believes it runs, the chipset holds the processor in reset
        elif stage in STAGES:
            code = 'waiting'
        else:
            code = 'standby' if b.output('E4') else 'off'
        if code == 'waiting' and self.stuck_since is not None and self.now - self.stuck_since > 1.0:
            code = 'stuck'
        return dict(code=code, state=state, stage=stage)

    def _watch_stage(self):
        """Since when the firmware waits. Counted by the time of the model, not by who looks at the page."""
        b = self.board
        waits = b is not None and b.found('power_state') not in (0, None) and b.found('stage_code') in STAGES
        self.stuck_since = None if not waits else self.now if self.stuck_since is None else self.stuck_since

    @property
    def revision(self):
        """Which bytes are changed: two equal answers mean the same firmware in memory."""
        return ','.join(f'{a:X}:{v:02X}' for a, v in sorted(self.patches.items()))

    def state(self, stream='charger', hood=False, look=None, rows=80):
        b, cfg, r = self.board, self.cfg, self.charger.registers
        pins = {p: b.output(p) for p in PINS} if b else {}
        pins.update({p: b.inputs.get((ord(p[0]) - 65, int(p[1])), 1) for p in INPUTS} if b else {})
        watts, doubt = self._watts(b)
        battery = self.battery
        out = dict(
            t=round(self.now, 2), cleared=self.cleared, paused=self.paused, pause_reason=self.pause_reason, speed=self.speed, crash=self.crash,
            image=self.image_info, status=self.status(), cfg=dict(cfg), pins=pins,
            leds=dict(power=self.far('A0'), charging=1 - self.far('A1'), full=1 - self.far('A2'), light=int(self.light)) if b else
            dict(power=0, charging=0, full=0, light=0),
            running=self.running, memory=self.memory_fed, works=self.works, picture=self.works and self.light and not self.asleep, asleep=self.asleep,
            computer=dict(ready=self.works and not self.pc_queue),
            charger=dict(registers={f'{k:02X}': v for k, v in sorted(self.charger.holds().items()) if k < 0xF0} if self.power.chip else {}, charging=self.charging, allowed=self.allowed,
                         short=self.power.flow.short, state=self._charger_state()),
            power=self._power_state(), noticed=self._noticed(), own=links.picture(self),
            battery=dict(charge=round(battery.charge, 2), millivolts=battery.millivolts, milliamps=round(battery.current),
                         asked=list(battery.asked), full=battery.full, status=battery.device.registers[0x16]),
            divider=dict(volts=round(self.adc_volts, 3) if self.fed else 0.0, code=self.adc_code if self.fed else None, watts=watts, doubt=doubt,
                         word=r.get(0x3F) if self.power.chip else None, read=bool(b and b.adc_known), seen=self.code_seen),
            wires=self.wires(), answers={k: dict(delay=v['delay'], set={f'{a:02X}': w for a, w in v['set'].items()}) for k, v in self.answers.items()},
            windows=self._windows_state(), rails=self._rails_state(), guard=dict(held=self.held, limit=self.limit, pressed=round(self.now - self.button_since, 1) if self.button_since is not None else 0), patches=self.patch_list(), rewinding=self.goal is not None,
            fan=round(self.fan), fan_real=self.fan_real and self._lit('5VS'), fan_duty=b.peci.duty if b else 0, cpu_seen=bool(b and b.peci.commands), bus=list(self.streams[stream])[-rows:] if stream in self.streams else [],
            events=list(self.events)[-rows:], keys=list(self.keys)[-12:], text=self.decoder.text,
            waits=[[round(t, 2), pin, level, code] for t, pin, level, code in self.waits[-4:]],
            muted=self._muted(), pressed=list(self.pressed), layout=LAYOUTS[cfg['keyboard']], seen=sorted(b.pressed) if b else [], executed=self.executed, history=self.history,
            scenario={k: self.player.get(k) for k in ('id', 'caption', 'done', 'finished', 'touched')} if self.player else None,
            revision=self.revision, complete=self.complete)
        if hood:
            out['hood'] = self.hood(look)
        return out


class Forced:
    """A device that gives a chosen number for some registers and behaves as itself otherwise."""

    def __init__(self, device, chosen):
        self.device, self.chosen = device, chosen
        self.pointer, self.index = 0, 0

    def __getattr__(self, name):
        return getattr(self.device, name)

    def read(self, command, count):
        if command in self.chosen:
            return [self.chosen[command] & 255, self.chosen[command] >> 8][:count]
        return self.device.read(command, count)


def _text(memory, address):
    try:
        return nds32.decode(memory.__getitem__, address).text
    except (nds32.UnknownInstruction, IndexError):
        return '?'


def _nothing():
    pass
