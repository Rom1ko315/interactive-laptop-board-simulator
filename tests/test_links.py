"""Values that pull each other: what a hand moves, what follows, what a lock keeps. And the raw log that runs from the start."""
import json
import re
import unittest

from x415sim import server
from x415sim.core import battery, links, proof, sim as core
from x415sim.core.actions import BEFORE, DEFAULTS, BadAction

from .bench import Sim
from .test_simulator import IMAGE, ROOT, STRINGS, WORDS, needs_firmware


def move(sim, name, value):
    sim.do({'do': 'move', 'name': name, 'value': value})
    return shown(sim, name)


def lock(sim, name, on=True):
    sim.do({'do': 'lock', 'name': name, 'on': on})


def shown(sim, name):
    return sim.state()['own']['rows'][name][0]


def note(sim, name):
    return (sim.state()['own']['notes'].get(name) or [None])[0]


def on(seconds=8.0, **options):
    sim = Sim(STRINGS, IMAGE, **{'charge': 30, 'battery_speed': 0, 'autostart': True, **options})
    sim.advance(seconds)
    return sim


class AtRest(unittest.TestCase):
    """Without a firmware: the adapter carries everything, no current in the battery."""

    def test_the_curve_goes_both_ways(self):
        for tenth in range(-500, 1800):
            self.assertAlmostEqual(battery.level_of(battery.open_circuit(tenth / 10)), tenth / 10, 9)

    def test_volts_and_charge_are_each_other_backwards(self):
        sim = Sim(STRINGS)
        for charge in (0.5, 4, 14, 29.9, 33, 37, 44, 45.1, 61, 83, 99.5):
            move(sim, 'charge', charge)
            self.assertEqual(sim.battery.current, 0)
            volts = 1000 * battery.open_circuit(charge)
            move(sim, 'charge', 50)
            self.assertAlmostEqual(move(sim, 'volts', volts), volts, delta=0.51)
            self.assertAlmostEqual(sim.battery.charge, charge, 4)

    def test_a_cell_pulls_the_sum_and_the_other_stands(self):
        sim = Sim(STRINGS, charge=60)
        other = shown(sim, 'cell2')
        self.assertEqual(move(sim, 'cell1', 3700), 3700)
        self.assertEqual((shown(sim, 'cell2'), shown(sim, 'volts')), (other, 3700 + other))
        self.assertLess(shown(sim, 'charge'), 60)
        before = sim.battery.cells
        move(sim, 'volts', sum(before) + 200)               # the pack as a whole: both the same, the skew stays
        self.assertEqual(sim.battery.cells, (before[0] + 100, before[1] + 100))

    def test_past_the_ends_of_the_curve(self):
        sim = Sim(STRINGS, charge=50)
        self.assertEqual((move(sim, 'volts', 5000), shown(sim, 'charge'), note(sim, 'volts')), (5000, 0, 'below'))
        self.assertEqual((move(sim, 'volts', 9500), shown(sim, 'charge'), note(sim, 'volts')), (9500, 100, 'above'))
        saved = json.loads(json.dumps(sim.repro()))
        sim.restart()                                       # the same laptop from its start: it is still overcharged
        self.assertEqual((sim.battery.millivolts, sim.battery.charge), (9500, 100))
        move(sim, 'charge', 50)
        self.assertEqual((sim.battery.level, sim.cfg['beyond'], note(sim, 'volts')), (50, 0, None))
        self.assertEqual([a['do'] for _, a in saved['actions']], ['move', 'move'])

    def test_the_flat_piece_is_told(self):
        sim = Sim(STRINGS, charge=60)
        move(sim, 'volts', 7720)
        self.assertEqual(sim.state()['own']['notes']['volts'], ['flat', 14])
        move(sim, 'volts', 8000)
        self.assertIsNone(note(sim, 'volts'))

    def test_wrong_actions(self):
        for action in ({'do': 'move', 'name': 'adapter', 'value': 1}, {'do': 'move', 'name': 'volts'}, {'do': 'move', 'name': 'charge', 'value': 101}, {'do': 'move', 'name': 'cell1', 'value': float('nan')},
                       {'do': 'move', 'name': 'cpu_temp', 'value': 50.5}, {'do': 'lock', 'name': 'cpu_watts'}, {'do': 'lock', 'name': 'volts', 'on': 1}, {'do': 'move', 'value': 5}):
            sim = Sim(STRINGS)
            before = dict(sim.cfg)
            with self.assertRaises(BadAction):
                sim.do(action)
            self.assertEqual((sim.cfg, sim.actions), (before, []))

    def test_the_page_and_the_core_know_the_same_rows(self):
        page = (ROOT / 'x415sim' / 'web' / 'deep.js').read_text('utf-8')
        rows, locks = (set(re.findall(r'(\w+): ', re.sub(r'\[[^]]*]', '', re.search(rf'const {name} = {{(.*?)}};', page, re.S).group(1)))) for name in ('OWN', 'LOCK'))
        self.assertEqual((rows, locks), (set(links.MOVES), set(links.LOCKS)))
        words, source = STRINGS['ui']['own'], (ROOT / 'x415sim' / 'core' / 'links.py').read_text('utf-8')
        self.assertEqual(set(words['lock']['argues']), set(links.LOCKS))
        self.assertEqual(set(words['rows']), set(links.MOVES))
        codes = {'sum', 'below', 'above', 'held', 'flat', 'throttle', 'too_hot', 'stopped_other'} | {'stopped_' + c for c in ('no_battery', 'no_adapter', 'ilim', 'full', 'forbidden', 'no_order', 'watchdog')}
        self.assertEqual(set(words['notes']), codes)
        self.assertTrue(all(f"'{code.removeprefix('stopped_')}'" in source for code in codes))


class OldRuns(unittest.TestCase):
    def test_a_run_without_the_new_defaults_means_the_old_ones(self):
        self.assertTrue(DEFAULTS['autostart'] and DEFAULTS['heat_from_load'])
        sim = core.Sim(STRINGS)
        sim.do({'do': 'replay', 'options': {'charge': 40}, 'actions': []})
        self.assertEqual({k: sim.cfg[k] for k in BEFORE}, BEFORE)
        fresh = core.Sim(STRINGS).repro()['options']
        self.assertEqual({k: fresh[k] for k in BEFORE}, {k: True for k in BEFORE})      # a new run always says it

    def test_flags_mean_what_they_meant(self):
        sim = Sim(STRINGS, charge=50)
        sim.do({'do': 'set', 'values': dict(volts=7200, volts_manual=True)})
        self.assertEqual((sim.battery.charge, sim.battery.millivolts, sim.battery.ohm), (50, 7200, 0))
        sim.do({'do': 'set', 'values': dict(volts=7700, volts_manual=False)})           # "back" on the old page: only lets go
        self.assertEqual((sim.battery.charge, sim.battery.millivolts), (50, round(1000 * battery.open_circuit(50))))
        self.assertFalse(sim.cfg['smooth_locks'])

    @needs_firmware
    def test_an_old_lock_still_lowers_the_current(self):
        """volts_manual always took the current down near the charge voltage. The new lock does not."""
        old, new = on(), on()
        volts = old.battery.millivolts
        before = old.battery.current
        old.do({'do': 'set', 'values': dict(volts=volts, volts_manual=True)})
        lock(new, 'volts')
        self.assertLess(old.battery.current, before - 500)
        self.assertAlmostEqual(new.battery.current, before, delta=1)


@needs_firmware
class Running(unittest.TestCase):
    def test_there_and_back(self):
        for adapter in (True, False):
            for charge in (12, 37, 52, 88):
                sim = on(charge=charge)
                sim.do({'do': 'set', 'values': {'adapter': adapter}})
                sim.advance(2)
                for name in ('volts', 'cell1', 'cell2'):
                    level, start = sim.battery.level, shown(sim, name)
                    for step in (40, -60, 300, -200):
                        self.assertAlmostEqual(move(sim, name, start + step), start + step, delta=1)
                        self.assertEqual(sum(sim.battery.cells), sim.battery.millivolts)
                    move(sim, name, start)
                    self.assertEqual((shown(sim, name), sim.cfg['skew']), (start, 0), (adapter, charge, name))
                    self.assertAlmostEqual(sim.battery.level, level, 6)

    def test_who_follows_whom(self):
        sim = on(heat_from_load=True)
        sim.do({'do': 'move', 'name': 'charge', 'value': 60})
        self.assertLessEqual({'volts', 'cell1', 'cell2'}, set(sim.pulled['rows']))
        sim.do({'do': 'move', 'name': 'cpu_watts', 'value': 30})
        self.assertLessEqual({'charge_current', 'cpu_temp', 'volts'}, set(sim.pulled['rows']))
        sim = on()
        current, volts, drawn = sim.battery.current, sim.battery.millivolts, shown(sim, 'shunt_in')
        move(sim, 'charge_current', 1000)
        self.assertTrue(links.closed(sim.cfg, 'charge_current'))
        self.assertEqual((shown(sim, 'shunt_bat'), sim.battery.charge), (1000, 30))
        self.assertAlmostEqual(volts - sim.battery.millivolts, (current - 1000) * battery.RESISTANCE, delta=1)
        self.assertLess(shown(sim, 'shunt_in'), drawn)
        sim.advance(3)
        self.assertAlmostEqual(shown(sim, 'gauge'), 1000, delta=5)

    def test_a_current_nobody_allows(self):
        sim = on()
        move(sim, 'charge_current', 1500)
        self.assertIsNone(note(sim, 'charge_current'))
        sim.do({'do': 'set', 'values': {'adapter': False}})
        self.assertEqual((note(sim, 'charge_current'), sim.battery.current < 0), ('stopped_no_adapter', True))

    def test_closing_a_lock_moves_nothing(self):
        for setup in (dict(), dict(charge=60), dict(charge=95), dict(cpu_watts=25), dict(cpu_watts=1.0, rest_watts=1.0)):
            for adapter in (True, False):
                sim = on(heat_from_load=True, **setup)
                sim.do({'do': 'set', 'values': {'adapter': adapter}})
                sim.advance(2)
                for name in links.LOCKS:
                    before = links.aims(sim)
                    for closed in (True, False):
                        lock(sim, name, closed)
                        self.assertEqual([n for n in links.followed(before, links.aims(sim)) if n != name or not closed], [], (setup, adapter, name, closed))

    def test_a_lock_argues(self):
        sim = on()
        volts = shown(sim, 'volts')
        lock(sim, 'volts')
        move(sim, 'charge', 80)
        now, shut, free = sim.state()['own']['rows']['volts']
        self.assertEqual((now, shut), (volts, True))
        self.assertGreater(free, volts + 100)
        lock(sim, 'volts', False)
        self.assertEqual(shown(sim, 'volts'), free)
        lock(sim, 'cell1')
        self.assertEqual((move(sim, 'volts', 7000), note(sim, 'volts')), (free, 'sum'))         # the sum of two locked cells
        self.assertAlmostEqual(move(sim, 'cell1', 2700), 2700)
        self.assertEqual(shown(sim, 'volts'), sum(sim.battery.cells))
        self.assertIn('low', sim.battery.guards)

    def test_two_old_locks_at_once(self):
        """Runs of the old page can hold volts and cells together. The cells decide, and the page must not call the volts locked."""
        sim = on()
        sim.do({'do': 'set', 'values': dict(volts=3000, volts_manual=True, cells_manual=True, cell1=3900, cell2=3800)})
        now, shut, _ = sim.state()['own']['rows']['volts']
        self.assertEqual((now, shut, note(sim, 'volts')), (7700, False, 'sum'))

    def test_a_locked_sum_is_shared(self):
        sim = on()
        lock(sim, 'volts')
        whole = shown(sim, 'volts')
        move(sim, 'cell1', 4000)
        self.assertEqual((shown(sim, 'cell1'), shown(sim, 'cell2'), shown(sim, 'volts')), (4000, whole - 4000, whole))

    def test_a_lying_per_cent(self):
        sim = on()
        lock(sim, 'charge')
        move(sim, 'charge', 80)
        self.assertEqual((sim.battery.charge, sim.battery.device.registers[0x0D]), (30, 80))
        sim.advance(4)
        self.assertEqual(sim.charger.registers[0x37], 0x9E14)               # the firmware believes it: above 41 %
        volts = shown(sim, 'volts')
        move(sim, 'volts', volts - 500)
        self.assertEqual(shown(sim, 'charge'), 80)
        self.assertLess(sim.battery.charge, 30)

    def test_shunts_and_what_the_chip_reads(self):
        sim = on(charge=20, cpu_watts=1.0)
        read = shown(sim, 'shunt_bat')
        move(sim, 'shunt_bat_r', 20)
        self.assertAlmostEqual(shown(sim, 'shunt_bat'), read, delta=1)      # the chip sees what it ordered
        self.assertAlmostEqual(sim.battery.current, read / 2, delta=1)      # and half of it flows
        lock(sim, 'shunt_bat')
        move(sim, 'shunt_bat_r', 40)
        self.assertAlmostEqual(shown(sim, 'shunt_bat'), read, delta=1)

    def test_the_temperature_follows_until_it_is_touched(self):
        sim = on(heat_from_load=True)
        cold = sim.cpu_degrees
        move(sim, 'cpu_watts', 40)
        sim.advance(6)
        self.assertGreater(sim.cpu_degrees, cold + 15)
        self.assertIsNone(note(sim, 'cpu_temp'))            # still below its limit
        sim.advance(24)
        self.assertEqual((sim.cpu_degrees, note(sim, 'cpu_temp')), (100, 'throttle'))
        move(sim, 'cpu_temp', 45)
        sim.advance(6)
        self.assertEqual((sim.cpu_degrees, shown(sim, 'cpu_temp')), (45, 45))
        lock(sim, 'cpu_temp', False)
        sim.advance(3)
        self.assertGreater(sim.cpu_degrees, 50)

    def test_a_saved_run_and_a_rewind(self):
        sim = on(seconds=3)
        for name, value in (('volts', 7600), ('cell2', 4200), ('charge_current', 900), ('shunt_bat_r', 14), ('volts', 8111.5), ('cpu_temp', 71), ('volts', 5100), ('charge', 41)):
            sim.do({'do': 'move', 'name': name, 'value': value})
            sim.advance(0.7)
            if name == 'shunt_bat_r':
                lock(sim, 'cell1')
                lock(sim, 'charge_current', False)
        lock(sim, 'cell1', False)
        sim.advance(2)
        saved, other = json.loads(json.dumps(sim.repro())), core.Sim(STRINGS, IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(sim.now - other.now)
        a, b = sim.state(), other.state()
        self.assertEqual([a[k] for k in ('battery', 'power', 'charger', 'cfg')], [b[k] for k in ('battery', 'power', 'charger', 'cfg')])
        self.assertEqual((a['own']['rows'], sim.battery.level), (b['own']['rows'], other.battery.level))
        now = sim.battery.level
        sim.do({'do': 'rewind', 'seconds': 2})
        while sim.goal is not None:
            sim.advance(1)
        sim.do({'do': 'pause', 'on': False})
        sim.advance(2)
        self.assertEqual(sim.battery.level, now)

    def test_was_it_because_of_the_drag(self):
        sim = on()
        for volts in (8000, 7900, 7800):
            sim.do({'do': 'move', 'name': 'volts', 'value': volts})
            sim.advance(0.1)
        self.assertEqual(proof.last_change(sim.actions, 'volts'), (0, 3))
        self.assertTrue(proof.ask(STRINGS, IMAGE, json.loads(json.dumps(sim.repro())), 'volts')['found'])

    def test_an_adapter_starts_the_laptop(self):
        """As on the board. A ready-made run and an experiment begin with a hand on the button, and they say so."""
        sim = core.Sim(STRINGS, IMAGE)
        sim.advance(2)
        self.assertTrue(sim.running)
        sim.do({'do': 'scenario', 'id': 'dec31'})
        sim.advance(0.9)
        self.assertFalse(sim.running or sim.cfg['autostart'])
        sim.advance(1.5)
        self.assertTrue(sim.running)


@needs_firmware
class RawLog(unittest.TestCase):
    FOUR = list(server.WATCHED)

    def watched(self, streams):
        sim = on(1.0)
        sim.do({'do': 'raw', 'streams': streams})
        sim.advance(4)
        return sim

    def test_lines_stand_in_the_order_of_time(self):
        sim = self.watched(self.FOUR)
        rows, _ = sim.raw_rows()
        self.assertGreater(len(rows), 300)
        self.assertEqual([r[1] for r in rows], sorted(r[1] for r in rows))
        self.assertNotEqual([r[0] for r in rows], sorted(r[0] for r in rows))       # they were written down in another order
        self.assertEqual({r[2] for r in rows} - set(self.FOUR), set())
        newest = max(r[0] for r in rows)
        self.assertEqual(sim.raw_rows(newest)[0], [])

    def test_the_loud_stream_pushes_nobody_out(self):
        quiet, loud = self.watched(self.FOUR), self.watched([*self.FOUR, 'registers'])
        self.assertEqual([r[1:] for r in [*quiet.raw, *quiet.raw_beats]], [r[1:] for r in [*loud.raw, *loud.raw_beats]])
        self.assertGreater(len(loud.raw_noise), 5000)
        rows, left = loud.raw_rows()
        self.assertEqual((sum(r[2] == 'registers' for r in rows), left > 1000), (100, True))
        self.assertEqual(len(loud.raw_rows(everything=True)[0]), loud.raw_kept)

    def test_a_slow_computer_stops_it_once(self):
        driver = server.Driver(WORDS)
        driver.sim.load(IMAGE)
        self.assertEqual(driver.sim.raw_streams, server.WATCHED)
        driver.rate = 0.5
        for now in (1, 2, server.PATIENCE + 1.1):
            self.assertFalse(driver.sim.raw_rests)
            driver.pace.spare(now)
        self.assertTrue(driver.sim.raw_rests)
        driver.sim.advance(1)
        self.assertEqual(driver.sim.raw_kept, 0)
        driver.sim.do({'do': 'raw', 'streams': self.FOUR})                          # a person wants it anyway
        for now in (10, 20):
            driver.pace.spare(now)
        self.assertFalse(driver.sim.raw_rests)
        driver.sim.do({'do': 'speed', 'value': 5})                                  # another speed is another try
        for now in (30, 40):
            driver.pace.spare(now)
        self.assertTrue(driver.sim.raw_rests)


if __name__ == '__main__':
    unittest.main()
