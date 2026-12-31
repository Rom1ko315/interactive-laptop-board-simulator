"""Supplies: the rules alone, the same rules in time, and what the real firmware does about them."""
import heapq
import itertools
import json
import unittest

from x415sim.core import rails
from .bench import Sim
from x415sim.core.values import Values

from .test_simulator import IMAGE, STRINGS, needs_firmware

ALL = dict(E0=1, E1=1, E2=1, E3=1, E4=1, E5=1, S3=1, S4=1, H3=1, H4=1, H5=1, H6=1)
VOLTS = Values(STRINGS['board']).table('v_')
TIMES = {**Values(STRINGS['board']).table('t_'), 'I1': 8.0, 'I2': 0.7, 'I3': 1.6, 'I4': 1.5}


def lost(**changes):
    """Everything that is missing when one thing is wrong."""
    faults = {k: v for k, v in changes.items() if isinstance(v, str)}
    on = rails.solve({**ALL, **{k: v for k, v in changes.items() if not isinstance(v, str)}}, faults)
    return {n for n, there in on.items() if not there}


class Rules(unittest.TestCase):
    def test_whole_board(self):
        self.assertEqual(lost(), set())

    def test_both_first_supplies_make_one_ready_line(self):
        self.assertIn('I4', lost(E3=0))
        self.assertNotIn('3VA_DSW', lost(E3=0))
        self.assertIn('I4', lost(E5=0))

    def test_usb_command_does_nothing_for_the_start(self):
        self.assertEqual(lost(E1=0), set())

    def test_every_member_of_the_big_and(self):
        for part in ('PG_1V2', 'PG_2V5', 'PG_AUX', 'I1', 'I4'):
            self.assertLessEqual({'I2', 'I3', 'CORE'}, lost(**{part: 'held'}), part)
        self.assertIn('I2', lost(S3=0))
        for part in ('5VS', '1V8S', 'VTT'):                 # nobody notices these
            self.assertEqual(lost(**{part: 'dead'}), {part})

    def test_18_volts_hide_behind_33(self):
        gone = lost(**{'1V8SUS': 'dead'})
        self.assertIn('I1', gone)
        self.assertNotIn('3VSUS', gone)

    def test_short_behind_a_switch_takes_the_source(self):
        self.assertLessEqual({'3VS', '3VA_DSW', 'I4'}, lost(**{'3VS': 'short'}))

    def test_every_fault_can_be_solved_and_named(self):
        for part, kinds in rails.FAULTS.items():
            for kind in kinds:
                self.assertIn(part, lost(**{part: kind}))
                self.assertIn(kind, STRINGS['ui']['rails']['kinds'])
            self.assertIn(part, {**STRINGS['names']['supplies'], **STRINGS['names']['signals']})


class Meter(unittest.TestCase):
    def read(self, faults=None, **lines):
        lines = {**ALL, **lines}
        return rails.meter(rails.solve(lines, faults), lines, {}, VOLTS, pulled=(faults or {}).get('I2') != 'pull')

    def test_a_diode_is_not_zero(self):
        self.assertEqual(self.read()['I2'], [3.36, 3.36])           # its pull-up hangs on +3VS
        self.assertEqual(self.read({'PG_2V5': 'held'})['I2'], [0.2, 0.4])
        self.assertEqual(self.read({'3VS': 'dead'})['I2'], [0.0, 0.0])
        self.assertEqual(self.read({'I2': 'pull'})['I2'], [0.0, 0.0])
        self.assertEqual(self.read({'PG_AUX': 'held'})['RSMRST'], [0.35, 0.8])         # ten times the current: 1 kOhm, not 10
        self.assertEqual(self.read({'I3': 'held'})['PWROK'], [0.35, 0.8])
        self.assertEqual(self.read(H3=0)['RSMRST'], [0.0, 0.0])

    def test_nobody_invents_the_core_voltage(self):
        self.assertIsNone(self.read()['CORE'])


class Clock:
    """The least a board must be for the supplies."""

    def __init__(self, faults=None, **lines):
        self.time, self.queue, self.order, self.told = 0.0, [], itertools.count(), []
        self.lines = {**dict.fromkeys(ALL, 0), **lines}
        self.tree = rails.Rails(self, TIMES, faults if faults is not None else {}, set())
        self.tree.update()

    def after(self, seconds, action):
        heapq.heappush(self.queue, (self.time + seconds, next(self.order), action))

    def at_board(self, line):
        return self.lines[line]

    def net(self, line):
        return self.tree.on[line]

    def one_wire(self, line):
        return line,

    def ready(self, line, level):
        self.told.append((round(self.time * 1000, 3), line, level))

    def settled(self):
        pass

    def note(self, *_):
        pass

    def set(self, wait=0.0, **lines):
        """Change commands, then let so many milliseconds go by."""
        self.lines.update(lines)
        self.tree.update()
        end = self.time + wait / 1000
        while self.queue and self.queue[0][0] <= end:
            self.time, _, action = heapq.heappop(self.queue)
            action()
        self.time = end
        return self


class InTime(unittest.TestCase):
    def test_a_planned_rise_is_cancelled(self):
        """The old model forgot to: with a delay above 2 ms the line rose after its command had fallen."""
        for delay in (1.0, 2.5, 3.0, 8.0):
            clock = Clock()
            clock.tree.times = {**TIMES, 'I4': delay, 'I1': delay}
            clock.set(0.9, E3=1, E5=1, E4=1)
            clock.set(60, E3=0, E5=0, E4=0)
            self.assertEqual((clock.tree.on['I4'], clock.tree.on['I1'], clock.told), (False, False, []), delay)

    def test_times_are_counted_from_the_command(self):
        clock = Clock().set(100, E3=1, E5=1)
        clock.set(100, E4=1)
        clock.set(35, E2=1, S4=1).set(20, E0=1, S3=1)
        self.assertEqual(clock.told, [(1.5, 'I4', 1), (108.0, 'I1', 1), (235.7, 'I2', 1), (237.3, 'I3', 1)])

    def test_a_long_wait_for_the_memory_counts(self):
        clock = Clock().set(50, E3=1, E5=1, E4=1)
        clock.set(20, E2=1, S4=1, E0=1, S3=1)
        self.assertEqual(next(t for t, line, _ in clock.told if line == 'I2'), 52.7)      # 2.5 V is the slowest

    def test_latch_stays_after_the_repair(self):
        faults = {'5VSUS': 'short'}
        clock = Clock(faults).set(50, E3=1, E5=1)
        self.assertEqual((clock.tree.latched, clock.tree.on['3VA_DSW']), ({'5VSUS'}, True))
        faults.clear()
        self.assertFalse(clock.set(50).tree.on['5VSUS'])
        clock.set(5, E3=0)
        self.assertTrue(clock.set(5, E3=1).tree.on['5VSUS'])

    def test_no_latch_where_the_data_sheet_has_none(self):
        faults = {'2V5': 'short'}
        clock = Clock(faults).set(50, E3=1, E5=1).set(50, E2=1, S4=1)
        faults.clear()
        self.assertTrue(clock.set(5).tree.on['2V5'])

    def test_both_views_agree(self):
        for part, kinds in rails.FAULTS.items():
            for kind in kinds:
                clock = Clock({part: kind}, **{k: 0 for k in ALL}).set(50, E3=1, E5=1, E4=1).set(50, E2=1, S4=1).set(50, E0=1, S3=1)
                self.assertEqual(clock.tree.on, rails.solve(clock.lines, {part: kind}), (part, kind))


@needs_firmware
class WithFirmware(unittest.TestCase):
    def on(self, *actions, seconds=3.0, **options):
        sim = Sim(STRINGS, IMAGE, **{'charge': 60, **options})
        for action in actions:
            sim.do(action)
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    @staticmethod
    def fault(part, kind):
        return {'do': 'fault', 'part': part, 'kind': kind}

    def test_late_answers_do_not_get_stuck(self):
        for delay in (2.5, 3.0, 8.0):
            sim = Sim(STRINGS, IMAGE, delay_I4=delay, delay_I1=delay)
            sim.advance(0.06)                                   # the firmware has just taken the commands away
            self.assertEqual((sim.board.source['I4'], sim.board.source['I1']), (0, 0), delay)

    def test_where_the_firmware_stops(self):
        for part, kind, stage in (('5VSUS', 'short', 0x50), ('3VA_DSW', 'dead', 0x50), ('1V8SUS', 'dead', 0x51), ('I1', 'held', 0x51),
                                  ('2V5', 'dead', 0x56), ('1V2', 'short', 0x56), ('I2', 'pull', 0x56), ('CORE', 'dead', 0x57)):
            sim = self.on(self.fault(part, kind))
            self.assertEqual((sim.status()['stage'], sim.running), (stage, False), part)
        self.assertEqual(self.on(self.fault('5VS', 'dead')).status()['code'], 'on')

    def test_a_cut_pin_is_not_always_off(self):
        for line, there in (('E3', True), ('E5', True), ('E4', True), ('E0', False), ('E1', True)):
            sim = self.on({'do': 'wire', 'line': line, 'cut': 'pin'})
            self.assertEqual(sim.running, there, line)
        sim = self.on({'do': 'wire', 'line': 'E2', 'cut': 'pin'})
        self.assertIsNone(sim.state()['rails']['points']['E2'][0])
        self.assertFalse(sim.running)
        self.assertTrue(self.on({'do': 'wire', 'line': 'E2', 'cut': 'pin', 'hang': 1}).running)

    def test_power_lost_on_the_run_resets_the_processor(self):
        sim = self.on()
        sim.do(self.fault('1V2', 'short'))
        sim.advance(0.1)
        self.assertFalse(sim.running)
        self.assertEqual(sim.state()['rails']['points']['I2'], [[0.2, 0.4], [3.36, 3.36]])
        self.assertEqual(sim.state()['rails']['latched'], ['1V2'])
        self.assertEqual(sim.status()['code'], 'reset_held')

    def test_repair_all_and_replay(self):
        sim = self.on(self.fault('2V5', 'dead'))
        saved = json.loads(json.dumps(sim.repro()))
        other = Sim(STRINGS, IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual(other.state()['rails'], sim.state()['rails'])
        self.assertEqual(other.executed, sim.executed)
        sim.do({'do': 'wire', 'mend': 'all'})
        sim.advance(2)
        self.assertTrue(sim.running)

    def test_a_run_saved_by_the_older_version_opens(self):
        """Format 1: whole-number delays, no faults of supplies, no ACPI. The page says that the run may go differently."""
        old = {'format': 'x415sim-1', 'options': {'r_top': 100.0, 'r_bottom': 56.0, 'charge': 60.0, 'source_volts': 19.0, 'keyboard': '14'},
               'actions': [[50, {'do': 'power', 'seconds': 0.2}], [200, {'do': 'wire', 'line': 'I2', 'short': 'gnd'}],
                           [250, {'do': 'set', 'values': {'delay_I2': 50, 'adapter': False}}]], 'seconds': 6.0}
        sim = Sim(STRINGS, IMAGE)
        sim.do({'do': 'replay', 'options': old['options'], 'actions': old['actions']})
        sim.advance(3.9)
        self.assertTrue(sim.running)
        sim.advance(2.1)
        self.assertEqual((sim.running, sim.cfg['delay_I2'], sim.repro()['format']), (False, 50, 'x415sim-6'))

    def test_gaps_seen_on_the_real_board(self):
        def when(sim, what, level, after=0.0):
            return next(e['t'] for e in sim.events if e['kind'] == 'output' and e['what'] == what and e['level'] == level and e['t'] > after)
        sim = self.on(seconds=1.0)
        up = next(e['t'] for e in sim.events if e['kind'] == 'chipset' and 'PLTRST#=1' in e['what'])
        self.assertAlmostEqual(up - when(sim, 'E0', 1, 1), 0.243, delta=0.003)
        sim = Sim(STRINGS, IMAGE, charge=60, autostart=True)
        sim.advance(1.5)
        # the board had 0.418: eight milliseconds are a known difference without a reason, and it must not grow unseen
        self.assertAlmostEqual(when(sim, 'E0', 1, 0.1) - when(sim, 'H3', 1), 0.410, delta=0.002)
        first = next(e['t'] for e in sim.streams['charger'] if e['kind'] == 'W')
        self.assertAlmostEqual(when(sim, 'H3', 1) - first, 0.2407, delta=0.005)


if __name__ == '__main__':
    unittest.main()
