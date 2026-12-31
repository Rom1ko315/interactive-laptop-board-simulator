"""One test for every finding of the fifth review, and the laws whose absence it proved with planted mistakes.

Where a trouble lived for one tick, every tick is looked at.
"""
import json
import unittest

from ec_emulator import nds32, versions
from x415sim.core import windows
from x415sim.core.actions import MAX_ACTIONS
from x415sim.core.battery import RESISTANCE
from .bench import Sim

from .invariants import put, violations
from .test_physics import after, boot, fault
from .test_simulator import IMAGE, STRINGS, needs_firmware


def wire(line, **state):
    return {'do': 'wire', 'line': line, **state}


def pins(sim):
    """-> {point: (now, should be)}"""
    return {n: tuple(p) for n, p in sim.state()['power']['pins'].items()}


def ticks(sim, seconds):
    """Every border of a tick, one after another."""
    for _ in range(round(seconds / 0.02)):
        sim.advance(0.02)
        yield sim


@needs_firmware
class Power(unittest.TestCase):
    def test_01_one_answer_wherever_we_come_from(self):
        """Two sources on one bus: the diode of the punctured switch holds it, the battery adds what its ohms allow."""
        seen = []
        for adapter in (True, False):
            sim = after(boot(12), 0.1, input_fault='switch_short', source_volts=8.2, adapter=adapter)
            asked, solve = [], sim.power.solve
            sim.power.solve = lambda *a: asked.append(1) or solve(*a)
            after(sim, 0.02, adapter=True)
            self.assertLessEqual(len(asked), 6)
            self.assertEqual(violations(sim), [])
            seen.append(tuple(round(x, 3) if isinstance(x, float) else x for x in sim.power.flow))
        self.assertEqual(*seen)
        flow = sim.power.flow
        self.assertAlmostEqual(flow.bus, 7.6, 6)
        self.assertAlmostEqual(flow.battery, -(sim.battery.emf - 7.6) / RESISTANCE * 1000, 3)
        self.assertAlmostEqual((flow.input - flow.battery) * flow.bus / 1000, 12, 3)

    def test_01_help_that_the_pack_cannot_give(self):
        """Its protection steps in once in a moment and does not let go in the same moment."""
        for values in (dict(shunt_bat_r=1.0, load=115), dict(shunt_bat_r=1.0, shunt_in_r=5.0, load=150)):
            sim = boot(10)
            sim.do(put(**values))
            self.assertEqual(violations(sim), [], values)
            for _ in ticks(sim, 0.6):
                self.assertEqual(violations(sim), [], values)
                self.assertGreater(sim.battery.current, -100, values)

    def test_01_an_old_current_trips_no_protection(self):
        """A new charge with the current of the last answer looks like too many volts, and nobody has them."""
        for charge in (90, 99.94999):
            sim = boot(12, charge=30)
            self.assertGreater(sim.battery.current, 2500)
            sim.do(put(charge=charge))
            for _ in ticks(sim, 1.0):
                self.assertEqual((sim.battery.guards, sim.battery.device.registers[0x16] & 0xD810), (set(), 0), (charge, sim.now))
            self.assertLess(max(sim.battery.cells), 4400)

    def test_01_no_steady_answer_is_said_aloud(self):
        sim = boot(4)
        solve, turn = sim.power.solve, []

        def torn(*a):
            turn.append(1)
            return solve(*a)._replace(bus=19.0 - len(turn) % 2)
        sim.power.solve = torn
        sim.advance(0.1)
        state = sim.state()['power']
        self.assertEqual((state['steady'], state['pins']['BUS'][0], [e['what'] for e in sim.events].count('unsteady')), (False, None, 1))
        sim.power.solve = solve
        sim.advance(0.02)
        self.assertTrue(sim.state()['power']['steady'])

    def test_06_the_charge_and_the_answer_end_together_every_tick(self):
        for values in (dict(charge=0.00001, adapter=False, battery_speed=1), dict(charge=0.1, adapter=False, battery_speed=2000)):
            sim = boot(12)
            sim.do(put(**values))
            for _ in ticks(sim, 0.4):
                self.assertEqual(violations(sim), [], (values, sim.now))
                self.assertEqual(sim.battery.gives, sim.fed, sim.now)
            self.assertEqual((sim.battery.charge, sim.fed, sim.battery.current, pins(sim)['BATDRV'][0]), (0, False, 0, 'closed'))
        sim, full = boot(12), 0
        sim.do(put(charge=99.94999, battery_speed=1))
        for _ in ticks(sim, 0.4):
            self.assertEqual(violations(sim), [])
            if sim.battery.full:
                full += 1
                self.assertEqual((sim.allowed, sim.battery.current), (False, 0))
        self.assertGreater(full, 10)

    def test_06_a_driver_needs_its_chip(self):
        sim = Sim(STRINGS, IMAGE, adapter=False, volts_manual=True, volts=2500, battery_guard=False)
        sim.advance(0.02)
        self.assertEqual((pins(sim)['VCC'][0], pins(sim)['BATDRV']), (2.2, ('closed', 'closed')))

    def test_07_a_weak_adapter_is_weak_for_a_whole_board_too(self):
        for battery in ('ok', 'none'):
            sim = boot(12, battery=battery)
            begun = sim.now
            sim.do(put(source_manual=True, source_watts=10.0))
            for _ in ticks(sim, 3.0):
                for name, (now, should) in pins(sim).items():
                    self.assertEqual(now, should, (battery, name, sim.now))
                self.assertEqual((sim.power.trips, sim.power.latched), (sim.whole.trips, sim.whole.latched))
                self.assertEqual(sim.power.trips > 0, sim.now > begun + 0.09, sim.now)      # it stands an overload for 0.1 s
            self.assertEqual(sim.power.trips, 2 if battery == 'ok' else 1)       # without a battery nobody loads it any more

    def test_charge_is_current_by_time(self):
        """mA * s / 3600 = mAh, and the capacity is what the battery itself says."""
        for values, sign in ((dict(battery_speed=1), 1), (dict(battery_speed=30), 1), (dict(battery_speed=30, adapter=False), -1)):
            sim = boot(12)
            sim.do(put(**values))
            begun, sum_ = sim.battery.charge, 0.0
            for _ in range(200):
                sum_ += sim.battery.current * 0.02 * values['battery_speed']
                sim.advance(0.02)
            self.assertGreater(sign * sum_, 0)
            self.assertAlmostEqual((sim.battery.charge - begun) / (sum_ / 3600 / sim.battery.device.registers[0x10] * 100), 1, 6)

    def test_volts_at_the_gates_and_at_the_shunts(self):
        sim = boot(12)
        self.assertEqual((pins(sim)['ACDRV'], pins(sim)['BATDRV']), ((25.43, 25.43), ('closed', 'closed')))
        after(sim, 0.02, shunt_in_r=5.0, shunt_bat_r=20.0)
        for _ in range(2):
            state = sim.state()['power']
            self.assertAlmostEqual(state['drop_input'], 0.005 * sim.power.flow.input, delta=0.051)
            self.assertAlmostEqual(state['drop_battery'], 0.02 * sim.power.flow.battery, delta=0.051)
            self.assertGreater(abs(sim.power.flow.battery), 1000)
            after(sim, 0.02, adapter=False)
        self.assertAlmostEqual(pins(sim)['BATDRV'][0], sim.power.flow.bus + 6, 2)


@needs_firmware
class Wires(unittest.TestCase):
    def points(self, sim):
        return {n: p[0] for n, p in sim.state()['rails']['points'].items()}

    def test_02_the_adapter_line_is_one_wire(self):
        for adapter, short, volts in ((False, 'gnd', 0), (True, 'vcc', 3.3), (False, 'vcc', 3.3), (True, 'gnd', 0)):
            sim = after(boot(4), 0, adapter=adapter)
            sim.do(wire('B0', short=short))
            for _ in range(2):
                state = sim.state()
                ends = state['wires'][0]
                self.assertEqual((pins(sim)['AC_IN'], ends['pin'], ends['far']), ((volts, 0 if adapter else 3.3), int(volts > 0), int(volts > 0)))
                sim.advance(0.1)

    def test_02_a_signal_made_high_is_high_for_everybody(self):
        sim = boot(4)
        for action in (wire('I2', mode='one'), fault('3VS')):
            sim.do(action)
        for _ in range(2):
            self.assertEqual((self.points(sim)['I2'], self.points(sim)['VTT'][0] > 0), ([3.3, 3.3], True))
            sim.do(wire('I1', short='next'))
            self.assertEqual((violations(sim), self.points(sim)['I1']), ([], [3.3, 3.3]))
            sim.advance(0.1)
        early = Sim(STRINGS, IMAGE)
        early.advance(1)
        for line in ('I2', 'I3'):
            early.do(wire(line, mode='one'))
            self.assertEqual((self.points(early)[line], violations(early)), ([3.3, 3.3], []))

    def test_02_two_lines_joined_every_tick(self):
        sim = boot(4)
        sim.do(wire('I1', short='next'))
        self.assertEqual(self.points(sim)['I1'], self.points(sim)['I2'])
        sim.do(fault('PG_1V2', 'held'))
        for _ in range(6):
            self.assertEqual((self.points(sim)['I1'], self.points(sim)['I2'], violations(sim)), ([0.2, 0.4], [0.2, 0.4], []))
            sim.advance(0.02)
        self.assertNotIn('I1', sim.state()['rails']['held'])        # the diode between two joined lines holds nothing
        early = Sim(STRINGS, IMAGE)
        early.advance(1)
        early.do(wire('I1', short='next'))          # the diode of the sleeping S3 holds them both
        self.assertEqual((self.points(early)['I1'], self.points(early)['I2'], violations(early)), ([0.2, 0.4], [0.2, 0.4], []))
        sim = boot(4)
        sim.do(wire('I1', short='next'))
        sim.do(fault('3VS'))                        # one pull-up is alive, the other has no supply, and no diode holds yet
        self.assertEqual((self.points(sim)['I1'], self.points(sim)['I2'], violations(sim)), (None, None, []))


@needs_firmware
class Time(unittest.TestCase):
    def test_08_the_memory_forgets_at_once(self):
        for before, part in (((), 'VTT'), ((wire('I3', short='vcc'),), 'CORE')):
            sim = boot(12)
            for action in before:
                sim.do(action)
            sim.do(fault(part))
            state = sim.state()
            self.assertEqual((state['works'], state['windows']['state'], state['computer']['ready'], violations(sim)), (False, 'dead', False, []), part)
            sim.do(fault(part, None))
            for _ in range(3):
                self.assertEqual((sim.works, sim.state()['windows']['state']), (False, 'dead'), part)
                sim.advance(0.1)
            sim.do({'do': 'os', 'what': 'reboot'})
            sim.advance(1)
            self.assertEqual((sim.works, sim.status()['code']), (True, 'on'), part)

    def test_09_a_step_lets_the_button_go(self):
        sim = Sim(STRINGS, IMAGE, charge=55)
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        begun = sim.now
        while sim.now < begun + 0.6:
            sim.do({'do': 'step', 'until': 'access'})
            self.assertEqual(sim.button_down, sim.now < begun + 0.2 or sim.opened < sim.ticks <= round((begun + 0.2) / 0.02), sim.now)
            self.assertEqual(sim.board.source.get('B3', 1), int(not sim.button_down))
        self.assertEqual(sim.releases, {})
        saved, other = json.loads(json.dumps(sim.repro())), Sim(STRINGS, IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual((other.board.source['B3'], other.button_down, other.releases), (1, False, {}))

    def test_09_a_finger_goes_away_whatever_happens_to_the_power(self):
        for values in (None, dict(battery='none', adapter=False)):
            sim = boot(4)
            sim.do({'do': 'power', 'seconds': 0.2})
            sim.advance(0.02)
            if values:
                after(sim, 0.04, **values)
                sim.do(put(adapter=True))
            else:
                sim.do({'do': 'repower'})
                self.assertEqual(sim.board.source['B3'], 0)         # the finger is still there
            sim.advance(0.3)
            self.assertEqual((sim.button_down, sim.board.source.get('B3', 1), sim.releases), (False, 1, {}))
            sim.advance(17.7)
            self.assertNotEqual(sim.status()['code'], 'held_button')

    def test_09_no_ghost_presses_the_button(self):
        """The press that waits for the supply is gone together with the supply."""
        sim = Sim(STRINGS, IMAGE, adapter=False, charge=55)
        sim.advance(4)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(0.1)
        after(sim, 1.0, battery='none')
        after(sim, 3.0, adapter=True)
        self.assertEqual((sim.board.source.get('B3', 1), sim.running), (1, True))       # without any power CMOS is cleared: it starts, but not by the button
        self.assertEqual([e['what'] for e in sim.events if e['what'] in ('saw the button', 'autostart')], ['autostart'])
        sim = Sim(STRINGS, IMAGE, adapter=False, charge=55)
        sim.advance(4)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(0.1)
        after(sim, 1.0, battery='none')
        after(sim, 0.1, battery='ok')
        after(sim, 3.0, chipset_silent=True, adapter=True)                  # a chipset that starts nothing itself
        self.assertEqual((sim.board.source.get('B3', 1), sim.running), (1, False))

    def test_11_a_reset_keeps_both_its_times(self):
        def released(*actions):
            sim, rises = boot(4), []
            board, signals = sim.board, sim.board._chipset_signals

            def spy(s3, s4, reset):
                if reset and not board.reset_line:
                    rises.append(board.time + sim.offset - 4)
                signals(s3, s4, reset)
            board._chipset_signals = spy
            sim.do({'do': 'os', 'what': 'reboot'})
            for action in actions:
                sim.do(action)
            sim.advance(0.4)
            self.assertEqual(len(rises), 1, actions)
            return rises[0]
        self.assertAlmostEqual(released(), 0.154, 5)
        for line in ('H5', 'H6', 'I3'):
            for dip in (20, 150, 200):
                self.assertAlmostEqual(released(wire(line, mode='dip', value=dip)), max(0.154, dip / 1000 + 0.0077), delta=0.0001, msg=(line, dip))

    def test_11_a_chipset_that_fell_silent_starts_nothing(self):
        sim = Sim(STRINGS, IMAGE, autostart=True)
        sim.advance(0.4)
        after(sim, 2, chipset_silent=True)
        self.assertFalse(sim.running)

    def test_a_restart_wakes_a_sleeping_computer(self):
        sim = boot(4)
        for what in ('sleep', 'reboot'):
            sim.do({'do': 'os', 'what': what})
        self.assertFalse(sim.asleep)


class Record(unittest.TestCase):
    """No firmware needed."""

    def long(self):
        sim = Sim(STRINGS)
        sim.advance(0.2)
        for i in range(MAX_ACTIONS + 1):
            sim.do(put(lid=i % 2 == 0))
        return sim

    def test_10_a_cut_record_stays_cut(self):
        sim = self.long()
        saved = json.loads(json.dumps(sim.repro()))
        self.assertFalse(saved['complete'])
        for fields in (('options', 'actions'), ('options', 'actions', 'complete')):         # the mark is in the record itself
            other = Sim(STRINGS)
            other.do({'do': 'replay', **{k: saved[k] for k in fields}})
            other.advance(saved['seconds'])
            self.assertEqual((other.complete, other.repro()['complete'], other.repro()['actions']), (False, False, saved['actions']))
        older = [a for a in saved['actions'] if a[1]['do'] != 'lost'][:5]
        other.do({'do': 'replay', 'actions': older, 'complete': False})
        other.advance(0.4)
        self.assertFalse(other.complete)
        other.do({'do': 'replay', 'actions': older})
        other.advance(0.4)
        self.assertTrue(other.complete)

    def test_10_back_and_forward_over_the_cut(self):
        sim = self.long()
        sim.advance(0.2)
        sim.do({'do': 'rewind', 'seconds': 0.3})
        sim.advance(1)
        self.assertEqual((round(sim.now, 2), sim.complete), (0.1, True))
        sim.do({'do': 'pause', 'on': False})
        sim.advance(0.3)
        self.assertFalse(sim.complete)
        sim.do({'do': 'rewind', 'seconds': 0.3})
        sim.advance(1)
        sim.do(put(lid=True))                       # another way from here: that one is written down whole
        sim.do({'do': 'pause', 'on': False})
        sim.advance(0.3)
        self.assertTrue(sim.complete)

    def test_36_stop_here_means_here(self):
        sim = Sim(STRINGS)
        sim.advance(4)
        sim.do({'do': 'rewind', 'seconds': 1})
        sim.advance(0.2)
        sim.do({'do': 'rewind', 'seconds': 0})
        sim.do({'do': 'pause', 'on': False})
        sim.advance(5)
        self.assertEqual((round(sim.now, 2), sim.paused), (5.2, False))


def stores(image, name):
    """Addresses of the instructions that put this number into the page for Windows, with the one that prepares their base."""
    code, (offset, size), out = versions._code(image), windows.CELLS[name], []
    for start, (length, text) in code.items():
        high, at = windows.HIGH.match(text), start + length
        for _ in range(12 if high else 0):
            if at not in code:
                break
            store = windows.STORE.match(code[at][1])
            if store and store.group(2) == high.group(1) and int(high.group(2), 16) + int(store.group(3), 16) == windows.PAGE + offset:
                out.append((start, at))
            at += code[at][0]
    return out


@needs_firmware
class Windows(unittest.TestCase):
    def test_05_every_tick_after_the_turn(self):
        """83 ticks in a row Windows showed a charge while the battery was feeding the laptop, and nothing said it was old."""
        sim, shown = boot(12, charge=30), []
        for adapter in (False, True):
            sim.do(put(adapter=adapter))
            for _ in ticks(sim, 6.0):
                state = sim.state()['windows']
                value, old = state['page']['current'], state['ages']['current'][1]
                seen, real = value - 65536 if value > 32767 else value, sim.battery.current
                self.assertTrue(old or seen * real >= 0, (sim.now, seen, real))
                shown.append(old)
            self.assertFalse(shown[-1])
            self.assertIn(True, shown)

    def test_05_the_age_is_of_the_number_and_not_of_the_talk(self):
        sim = after(boot(12, charge=30), 12, battery='silent')
        self.assertGreater(sim.state()['windows']['ages']['left'][0], 11)
        sim.do(put(charge=5, battery='ok'))
        for _ in ticks(sim, 6.0):
            state = sim.state()['windows']
            self.assertTrue(state['ages']['left'][1] or state['page']['left'] == sim.battery.device.registers[0x0F], sim.now)
        self.assertFalse(state['ages']['left'][1])

    def test_05_what_was_never_read(self):
        sim = boot(12, battery='silent')
        state = sim.state()['windows']
        if state['page']['plugged'] & 2:
            self.assertEqual({n: state['ages'][n] for n in ('full', 'design')}, dict(full=[None, True], design=[None, True]))

    def test_05_the_steady_page_is_never_called_old(self):
        sim, oldest = boot(12, charge=30), 0
        for _ in ticks(sim, 8.0):
            ages = sim.state()['windows']['ages']
            self.assertEqual([n for n, (_, old) in ages.items() if old], [], sim.now)
            oldest = max(oldest, *(age for n, (age, _) in ages.items() if n not in windows.CONSTANT))
        self.assertLess(oldest, windows.OLD - 0.2)

    def test_05_the_end_of_the_scale_is_marked(self):
        sim = boot(12, charge=55, volts_manual=True, volts=3800, battery_guard=False)
        after(sim, 6, adapter=False, load=150)
        state = sim.state()
        self.assertLess(state['power']['battery'], -39000)
        self.assertEqual((state['windows']['page']['current'], state['windows']['ends']), (0x8000, ['current']))
        self.assertEqual(boot(12).state()['windows']['ends'], [])


@needs_firmware
class OtherBuilds(unittest.TestCase):
    """A build nobody has seen: a place found in the code is believed only when what is there agrees with what happens."""

    @staticmethod
    def changed(*bytes_):
        image = bytearray(IMAGE)
        image[-1] ^= 1
        for at, value in bytes_:
            image[at] = value
        return bytes(image)

    def test_a_right_find_in_other_builds_is_shown(self):
        """The same code under another fingerprint: everything is proved and shown, in a run with all that a battery can do."""
        sim, same = Sim(STRINGS, self.changed(), charge=30), Sim(STRINGS, IMAGE, charge=30)
        self.assertFalse(sim.known)
        for one in (sim, same):
            one.advance(1)
            one.do({'do': 'power', 'seconds': 0.2})
            one.advance(8.8)
        for values in (dict(adapter=False), dict(adapter=True, charge=60), dict(battery='silent'), dict(battery='ok', charge=80), dict(battery='none'),
                       dict(battery='ok'), dict(cpu_watts=40.0)):
            for one in (sim, same):
                one.do(put(**values))
            for _ in range(25):
                sim.advance(0.2), same.advance(0.2)
                a, b = sim.state(), same.state()
                self.assertEqual((a['windows']['state'], a['divider']['watts']), ('on', 45), (values, sim.now))
                self.assertEqual((a['windows']['page'], a['windows']['ages']), (b['windows']['page'], b['windows']['ages']))

    def test_03_watts_must_agree_with_the_order(self):
        mark = next(m for m in versions.LANDMARKS if 'adapter_watts' in m.found)
        code = versions._code(IMAGE)
        at = next(a for a in code if versions._fingerprint(versions._stretch(code, a, mark.length) or ['']) == mark.fingerprint)
        second = at + code[at][0]
        size, text = code[second]
        shown = []
        for value in range(256):                    # the same instruction with another address: a decoy with an unlucky number in it
            image = self.changed((second + size - 1, value))
            if nds32.decode(image.__getitem__, second)[1].split(',')[0] != text.split(',')[0] or value % 32:
                continue
            found = versions.search(image).found['adapter_watts']
            if found is None:
                continue
            sim = Sim(STRINGS, image)
            sim.advance(0.06)
            self.assertIsNone(sim.state()['divider']['watts'])          # the firmware has written no limit yet
            sim.advance(0.5)
            divider, real = sim.state()['divider'], sim.board.mem[0x8056E]
            shown.append(divider['watts'])
            self.assertIn(divider['watts'], (None, 0, real))
            if sim.board.mem[found] not in (0, 45):
                self.assertEqual((divider['watts'], divider['doubt']), (None, 'differs'))
        self.assertGreater(len(shown), 3)
        self.assertIn('watts_differs', STRINGS['ui']['circuit'])
        self.assertIn('watts_unproved', STRINGS['ui']['circuit'])

    def test_03_a_variable_lies_in_the_memory(self):
        mark = next(m for m in versions.LANDMARKS if 'adapter_watts' in m.found)
        code = versions._code(IMAGE)
        at = next(a for a in code if versions._fingerprint(versions._stretch(code, a, mark.length) or ['']) == mark.fingerprint)
        self.assertIsNone(versions.search(self.changed((at + 3, 0x99))).found['adapter_watts'])

    def broken_page(self, name):
        """-> images in which Windows would read another number under this name."""
        left, current = (stores(IMAGE, n) for n in ('left', 'current'))
        self.assertTrue(left and current)
        (base, a), (_, b) = left[0], current[0]
        swap = [(x + 3, IMAGE[y + 3]) for (_, x), (_, y) in zip(left, current)] + [(y + 3, IMAGE[x + 3]) for (_, x), (_, y) in zip(left, current)]
        return dict(swapped=self.changed(*swap), moved=self.changed(*((y + 3, IMAGE[y + 3] + 8) for _, y in current)),
                    base=self.changed(*((x + 3, IMAGE[x + 3] + 1) for x, _ in current)))[name]

    def check_page(self, name):
        image = self.broken_page(name)
        sim = Sim(STRINGS, image, charge=30)
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        for _ in range(60):
            sim.advance(0.2)
            state = sim.state()['windows']
            self.assertNotEqual(state['state'], 'on', sim.now)
            self.assertEqual(state['page'], {})
        self.assertIn(state['state'], ('differs', 'unchecked'))
        self.assertIn(state['state'], STRINGS['ui']['windows']['states'])
        return state['state']

    def test_04_two_numbers_change_places(self):
        self.assertEqual(self.check_page('swapped'), 'differs')

    def test_04_a_number_goes_elsewhere(self):
        self.check_page('moved')

    def test_04_the_base_is_another_one(self):
        self.check_page('base')

    def test_04_a_changed_byte_in_a_known_build_counts_too(self):
        sim = Sim(STRINGS, IMAGE, charge=30)
        for _, at in stores(IMAGE, 'current'):
            sim.do({'do': 'poke', 'address': at + 3, 'bytes': [IMAGE[at + 3] + 8]})
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(11)
        self.assertEqual((sim.state()['windows']['state'], sim.state()['windows']['page']), ('differs', {}))
        whole = boot(12, charge=30)
        whole.do({'do': 'poke', 'address': len(IMAGE) - 1, 'bytes': [IMAGE[-1] ^ 1]})         # a byte that changes nothing
        whole.advance(3)
        self.assertEqual(whole.state()['windows']['state'], 'on')

    def test_04_nothing_to_compare_with(self):
        sim = Sim(STRINGS, self.changed(), charge=30, battery='none')
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(11)
        self.assertEqual(sim.state()['windows']['state'], 'unproved')
        self.assertIn('unproved', STRINGS['ui']['windows']['states'])


if __name__ == '__main__':
    unittest.main()
