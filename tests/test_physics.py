"""One test for every finding of the third review (numbers in the names are its numbers)."""
import json
import unittest

from x415sim.core.actions import BadAction
from .bench import Sim

from .invariants import put
from .test_simulator import IMAGE, STRINGS, needs_firmware


def boot(until=4.0, charge=55, before=(), **options):
    sim = Sim(STRINGS, IMAGE, charge=charge, battery_speed=0, **options)
    for action in before:
        sim.do(action)
    sim.advance(1)
    sim.do({'do': 'power', 'seconds': 0.2})
    sim.advance(until - 1)
    return sim


def after(sim, seconds=0.1, **values):
    sim.do(put(**values))
    sim.advance(seconds)
    return sim


def fault(part, kind='dead'):
    return {'do': 'fault', 'part': part, 'kind': kind}


@needs_firmware
class Power(unittest.TestCase):
    def test_01_nothing_works_from_nothing(self):
        for volts in (0, 3000):
            sim = boot(adapter=False, volts_manual=True, volts=volts, battery_guard=False)
            self.assertEqual((sim.status()['code'], sim.board, sim.battery.current), ('no_power', None, 0))
        sim = after(boot(), 1, adapter=False, battery_guard=False, cpu_watts=150.0, rest_watts=100.0)
        self.assertFalse(sim.running)               # 250 W is more than this battery can give at any current
        self.assertGreaterEqual(min(sim.battery.cells), 0)
        self.assertIn('collapsed', [e['what'] for e in sim.events])

    def test_02_a_low_cell_does_not_help_the_adapter(self):
        sim = after(boot(), 2, cells_manual=True, cell1=2700, cpu_watts=45.0)
        self.assertIn('low', sim.battery.guards)
        self.assertEqual((sim.battery.current, sim.power.flow.helping, sim.running), (0, False, True))

    def test_03_no_source_no_charge(self):
        sim = boot(10)
        self.assertGreater(sim.battery.current, 1000)
        charge = sim.battery.charge
        sim.do(put(adapter=False))
        self.assertLess(sim.battery.current, -1000)         # at once, not a second later
        sim.advance(0.2)
        self.assertLessEqual(sim.battery.charge, charge)
        self.assertEqual(after(boot(10), 0.02, battery='none').battery.current, 0)
        empty = after(boot(10), 0, charge=0.0)
        after(empty, 0.2, adapter=False)
        self.assertEqual((empty.fed, empty.battery.charge), (False, 0))
        back = after(boot(10), 4, adapter=False)
        after(back, 1.32, adapter=True)
        self.assertGreaterEqual(back.battery.current, 0)

    def test_04_help_is_not_charge(self):
        sim = after(boot(10), 0.02, cpu_watts=45.0)
        state = sim.state()
        self.assertEqual((state['power']['helping'], state['charger']['charging'], sim.battery.current < -1000), (True, False, True))
        self.assertEqual((sim.charger.value(0x37)[0] & 2, int(state['charger']['registers']['37']) & 2), (2, 2))
        self.assertEqual(after(sim, 0.1, cpu_watts=7.0).charger.value(0x37)[0] & 2, 0)

    def test_05_a_discharge_keeps_its_sign(self):
        sim = after(boot(12), 3, adapter=False, gauge_manual=True, gauge=-20000)
        self.assertEqual(sim.battery.device.registers[0x0A], 65536 - 20000)
        sim.battery.average = -90000.0
        sim.battery.publish()
        self.assertEqual(sim.battery.device.registers[0x0B], 0x8000)        # the end of the scale, still negative

    def test_06_07_08_gates_and_ilim_follow_the_path(self):
        def pins(sim):
            return {n: p[0] for n, p in sim.state()['power']['pins'].items()}
        dead = pins(after(boot(), 1, input_fault='bus_short'))
        self.assertEqual((dead['BUS'], dead['ILIM']), (0, 0))
        battery = pins(boot(adapter=False, input_fault='switch_short'))
        self.assertAlmostEqual(battery['BATDRV'], battery['BUS'] + 6, 2)
        silent = Sim(STRINGS, IMAGE, adapter=False, battery='silent')
        self.assertTrue(silent.fed)                 # it does not talk, but it is still connected
        self.assertIsNotNone(silent.board)

    def test_09_a_flat_battery_gets_little(self):
        sim = after(boot(10), 1, volts_manual=True, volts=2000)
        self.assertEqual(sim.battery.current, 500)

    def test_10_over_voltage_is_measured_behind_the_diode(self):
        self.assertEqual(boot(2, source_volts=26.1).source, 'ok')
        self.assertEqual(boot(2, source_volts=26.5).source, 'high')

    def test_10a_a_closed_input_carries_nothing(self):
        sim = boot(10)
        sim.do(put(adapter=False))
        self.assertEqual(sim.state()['power']['input'], 0)
        sim = after(boot(10, charge=30), 0.02, cpu_watts=95.0)
        self.assertEqual((sim.power.latched, sim.state()['power']['input']), ('acoc', 0))


@needs_firmware
class Start(unittest.TestCase):
    def test_11_a_reset_cancels_what_the_chipset_planned(self):
        sim = Sim(STRINGS, IMAGE, autostart=True)
        sim.advance(0.4)
        sim.do({'do': 'wire', 'line': 'H3', 'short': 'gnd'})
        sim.advance(2)
        self.assertEqual((sim.running, sim.board.chip), (False, dict(rsmrst=0, pwrok=0, sys=0)))

    def test_12_13_without_5_volts(self):
        sim = boot(9, before=[fault('5VS')])
        self.assertEqual((sim.fan, sim.board.peci.speed), (0, 0))
        self.assertNotIn('temperature', {e['who'] for e in sim.streams['sensors'] if e['kind'] != 'N'})
        self.assertEqual(sim.limit, 100)            # the firmware could not write its 80
        self.assertEqual(after(sim, 0.5, board_temp=85).status()['code'], 'on')
        self.assertEqual(after(sim, 0.5, board_temp=101).status()['code'], 'held_hot')      # its own output still works

    def test_14_four_different_things(self):
        sim = boot(16, before=[fault('VTT')])
        state = sim.state()
        self.assertEqual([state[n] for n in ('running', 'memory', 'works', 'picture')], [True, False, False, False])
        self.assertEqual((state['status']['code'], state['windows']['state'], state['computer']['ready']), ('no_memory', 'dead', False))
        whole = boot(16)
        self.assertTrue(whole.state()['picture'])
        whole.do(fault('VTT'))
        whole.advance(0.1)
        whole.do(fault('VTT', None))
        whole.advance(1)
        self.assertFalse(whole.works)               # memory that comes back does not wake a computer that has lost it

    def test_16_nobody_remembers_without_power(self):
        sim = after(boot(), 0.3, board_temp=85)
        self.assertEqual(sim.held, 'hot')
        after(sim, 1, adapter=False, battery='none')
        self.assertEqual((sim.limit, sim.held, sim.charger.registers[0x12]), (100, None, 0xE108))
        self.assertEqual(after(sim, 1, adapter=True).status()['code'], 'standby')

    def test_17_repower_opens_every_latch(self):
        sim = Sim(STRINGS, IMAGE)
        after(sim, 8, input_fault='gate_leak')
        self.assertEqual(sim.source, 'latched')
        sim.do({'do': 'repower'})
        self.assertEqual((sim.source, sim.power.tries), ('retry', 1))

    def test_18_a_debugger_does_not_stop_the_world(self):
        sim = after(boot(), 0, board_temp=85)
        begun = sim.now
        for _ in range(4000):
            sim.do({'do': 'step', 'until': 'access'})
            if sim.held or sim.now > begun + 1:
                break
        self.assertEqual(sim.held, 'hot')
        self.assertLess(sim.now, begun + 0.3)

    def test_19_exactly_seventeen_seconds(self):
        sim = boot()
        sim.do({'do': 'power', 'seconds': 17})
        sim.advance(17.1)
        self.assertIn('held_button', [e['what'] for e in sim.events])

    def test_a_short_click_is_long_enough(self):
        sim = Sim(STRINGS, IMAGE, charge=55)
        sim.advance(1)
        sim.do({'do': 'power', 'down': True})
        sim.do({'do': 'power', 'down': False})
        sim.advance(1)
        self.assertTrue(sim.running)

    def test_20_volts_come_before_the_ready_line(self):
        sim = Sim(STRINGS, IMAGE, charge=55)
        tree, times = sim.board.tree, {}
        old = type(tree)._set

        def spy(self, name, level):
            if level and name not in times and self.board.time > 0.5:
                times[name] = self.board.time
            return old(self, name, level)
        type(tree)._set = spy
        try:
            sim.advance(1)
            sim.do({'do': 'power', 'seconds': 0.2})
            sim.advance(1)
        finally:
            type(tree)._set = old
        self.assertLess(times['2V5'], times['1V2'])
        self.assertAlmostEqual(times['PG_2V5'] - times['2V5'], 0.002, delta=0.0002)

    def test_21_a_request_needs_its_supply(self):
        sim = after(boot(10), 0.02, source_volts=17.4)
        self.assertEqual(sim.throttle, ['SAG'])
        sim.advance(0.1)
        self.assertEqual(sim.throttle, [])
        dark = boot(before=[fault('5VS')], charge=30)
        after(dark, 0.02, source_volts=17.4, cpu_watts=60.0)
        self.assertTrue(dark.power.prochot)
        self.assertEqual((dark.throttle, 'sag' in [e['what'] for e in dark.events]), ([], False))

    def test_21a_nobody_sleeps_without_power(self):
        sim = boot()
        sim.do({'do': 'os', 'what': 'sleep'})
        self.assertTrue(sim.asleep)
        self.assertFalse(after(sim, 0.1, adapter=False, battery='none').asleep)


@needs_firmware
class Meter(unittest.TestCase):
    def test_22_one_wire_one_voltage(self):
        sim = boot(3)
        sim.do({'do': 'wire', 'line': 'I2', 'short': 'next'})
        sim.do({'do': 'wire', 'line': 'I3', 'short': 'gnd'})
        sim.advance(0.1)
        points = sim.state()['rails']['points']
        self.assertEqual((points['I2'][0], points['I3'][0], sim.board.net('I2')), ([0, 0], [0, 0], 0))
        self.assertFalse(sim.board.tree.on['CORE'])

    def test_23_24_a_short_is_seen_at_both_ends(self):
        for short, level in (('gnd', 0), ('vcc', 1)):
            sim = boot(3)
            sim.do({'do': 'wire', 'line': 'I2', 'short': short})
            sim.advance(0.04)
            wire = sim.state()['wires'][0]
            self.assertEqual((wire['pin'], wire['far'], sim.state()['rails']['points']['I2'][0][0]), (level, level, 3.3 * level))
        early = Sim(STRINGS, IMAGE)
        early.advance(0.5)
        early.do({'do': 'wire', 'line': 'I2', 'short': 'vcc'})
        self.assertEqual(early.state()['rails']['points']['I2'], [[3.3, 3.3], [0, 0]])
        out = boot(3)
        out.do({'do': 'wire', 'line': 'E0', 'short': 'gnd'})
        wire = out.state()['wires'][0]
        self.assertEqual((wire['pin'], wire['command'], wire['fight']), (0, 1, True))

    def test_25_26_what_should_be_has_its_own_history(self):
        sim = Sim(STRINGS, IMAGE)
        sim.advance(1)
        for now, should in after(sim, 1, source_volts=17.4).state()['power']['pins'].values():
            self.assertEqual(now, should)
        self.assertGreater(after(boot(10), 2, input_fault='gate_leak').state()['power']['pins']['IADP'][1], 0.1)

    def test_29_30_dead_things_show_nothing(self):
        dead = after(Sim(STRINGS, IMAGE), 1, adapter=False, battery='none').state()
        self.assertEqual((dead['divider']['volts'], dead['divider']['code'], dead['divider']['word'], dead['charger']['registers']), (0, None, None, {}))
        sim = boot()
        sim.do({'do': 'wire', 'line': 'E0', 'short': 'gnd'})
        sim.advance(1)
        self.assertEqual(sim.state()['leds']['light'], 0)


@needs_firmware
class Computer(unittest.TestCase):
    def test_31_32_old_numbers_are_called_old(self):
        sim = boot(12)
        self.assertFalse(any(old for _, old in sim.state()['windows']['ages'].values()))
        sim.do(put(adapter=False))
        self.assertTrue(sim.state()['windows']['ages']['current'][1])       # it is from before the turn
        sim.advance(5)
        self.assertFalse(sim.state()['windows']['ages']['current'][1])
        after(sim, 12, battery='silent')
        age, old = sim.state()['windows']['ages']['volts']
        self.assertTrue(old and 10 < age < 14)

    def test_33_another_computer_from_the_next_start(self):
        sim = after(boot(12), 3, computer='bios')
        self.assertEqual([sim.state()['windows'][n] for n in ('state', 'later')], ['on', True])
        sim.do({'do': 'os', 'what': 'reboot'})
        sim.advance(3)
        self.assertEqual([sim.state()['windows'][n] for n in ('state', 'later')], ['none', False])

    def test_34_the_session_ends_with_the_reset(self):
        sim = boot(12)
        sim.do({'do': 'os', 'what': 'reboot'})
        self.assertEqual(sim.state()['windows']['page'], {})

    def test_41_one_set_of_hooks(self):
        sim = boot(12)
        hooks = dict(sim.board.write_hooks)
        for _ in range(3):
            sim.do({'do': 'os', 'what': 'reboot'})
            sim.advance(9)
        self.assertEqual({k: v for k, v in sim.board.write_hooks.items() if hooks.get(k) is not v}, {})


class History(unittest.TestCase):
    """No firmware needed: only what was done and when."""

    def test_35_back_after_a_finished_replay(self):
        sim = Sim(STRINGS)
        sim.do({'do': 'replay', 'actions': [[1, put(lid=True)]]})
        sim.advance(0.04)
        sim.do(put(lid=False))
        sim.advance(0.04)
        sim.do({'do': 'rewind', 'seconds': 0.02})
        sim.advance(0.1)
        self.assertEqual((round(sim.now, 2), sim.cfg['lid'], len(sim.actions)), (0.06, False, 2))

    def test_36_no_way_back_into_what_was_not_written(self):
        sim = Sim(STRINGS)
        sim.advance(0.2)
        sim.do({'do': 'pause'})
        for i in range(20001):
            sim.do(put(lid=i % 2 == 0))
        self.assertEqual((sim.complete, sim.cfg['lid']), (False, True))
        sim.do({'do': 'rewind', 'seconds': 0})
        self.assertEqual((sim.complete, sim.cfg['lid']), (False, True))
        sim.do({'do': 'pause', 'on': False})
        sim.advance(0.2)
        with self.assertRaises(BadAction):
            sim.do({'do': 'rewind', 'seconds': 0.1})
        self.assertEqual((round(sim.now, 2), sim.cfg['lid']), (0.4, True))
        sim.do({'do': 'rewind', 'seconds': 0.3})
        sim.advance(1)
        self.assertEqual((round(sim.now, 2), sim.complete), (0.1, True))

    def test_37_38_what_a_replay_may_contain(self):
        sim = Sim(STRINGS)
        sim.do(put(charge=72))
        for wrong in (False, 0, '', {}, None):
            with self.assertRaises(BadAction):
                sim.do({'do': 'replay', 'actions': wrong})
        self.assertEqual(sim.cfg['charge'], 72)
        for load in (3, 156, 250):
            sim.do(put(load=load))
            self.assertEqual(sim.cfg['cpu_watts'] + sim.cfg['rest_watts'], load)

    @needs_firmware
    def test_39_a_new_image_runs(self):
        sim = Sim(STRINGS, IMAGE)
        sim.advance(0.4)
        sim.do({'do': 'rewind', 'seconds': 0.2})
        sim.advance(1)
        self.assertTrue(sim.paused)
        sim.load(IMAGE)
        sim.advance(0.5)
        self.assertEqual((sim.paused, sim.pause_reason, round(sim.now, 2)), (False, None, 0.5))

    @needs_firmware
    def test_40_one_timer_for_a_line(self):
        sim = Sim(STRINGS, IMAGE)
        sim.advance(0.2)
        sim.do({'do': 'pause'})
        begun = len(sim.board._events)
        for i in range(300):
            sim.do({'do': 'wire', 'line': 'B1', 'mode': 'late', 'value': 60000 - i % 2})
        self.assertLessEqual(len(sim.board._events), begun + 2)

    @needs_firmware
    def test_a_saved_run_repeats_all_of_this(self):
        sim = boot(3)
        for action in (put(cpu_watts=50.0), fault('5VS'), put(adapter=False), {'do': 'wire', 'line': 'I1', 'short': 'next'}, put(adapter=True, source_volts=18.0)):
            sim.do(action)
            sim.advance(0.7)
        saved, other = json.loads(json.dumps(sim.repro())), Sim(STRINGS, IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual((other.executed, other.state()['power'], other.state()['rails']), (sim.executed, sim.state()['power'], sim.state()['rails']))


if __name__ == '__main__':
    unittest.main()
