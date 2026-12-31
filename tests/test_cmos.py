"""The adapter turns the laptop on by itself only while CMOS is cleared: the experience of the owner, and the way the clock is fed."""
import json
import unittest

from x415sim.core.sim import Sim

from .invariants import put
from .test_simulator import IMAGE, STRINGS, needs_firmware


@needs_firmware
class Cmos(unittest.TestCase):
    def play(self, sim, *steps):
        """``steps``: (action, seconds after it)."""
        for action, seconds in steps:
            sim.do(action)
            sim.advance(seconds)
        return sim

    def used(self, **options):
        """A laptop that has started once and was shut down; the battery stayed in."""
        sim = Sim(STRINGS, IMAGE, charge=60, **options)
        sim.advance(3)
        self.assertEqual((sim.running, sim.cleared), (True, False))
        self.play(sim, ({'do': 'os', 'what': 'shutdown'}, 3))
        self.assertFalse(sim.running)
        return sim

    def test_the_first_start_is_the_only_one(self):
        sim = self.used()
        self.play(sim, (put(adapter=False), 5), (put(adapter=True), 5))
        self.assertEqual((sim.running, sim.cleared), (False, False))
        self.play(sim, ({'do': 'power', 'seconds': 0.2}, 3))
        self.assertTrue(sim.running)

    def test_the_button_counts_as_a_start_too(self):
        sim = Sim(STRINGS, IMAGE, charge=60, adapter=False)
        sim.advance(5)
        self.assertTrue(sim.cleared and not sim.running)
        self.play(sim, ({'do': 'power', 'seconds': 0.2}, 4), ({'do': 'os', 'what': 'shutdown'}, 5), (put(adapter=True), 4))
        self.assertEqual((sim.running, sim.cleared), (False, False))

    def test_without_battery_and_adapter_it_is_lost(self):
        sim = self.used()
        self.play(sim, (put(battery='none'), 2))
        self.assertFalse(sim.cleared)               # the adapter still feeds the clock
        self.play(sim, (put(adapter=False), 1))
        self.assertTrue(sim.cleared)
        self.play(sim, (put(adapter=True), 3))
        self.assertEqual((sim.running, sim.cleared), (True, False))
        self.assertEqual([e['what'] for e in sim.events if e['what'].startswith('cmos')], ['cmos_set', 'cmos_cleared', 'cmos_set'])

    def test_a_battery_that_only_keeps_silent_or_is_flat_keeps_it(self):
        for battery in (dict(battery='silent'), dict(charge=0)):
            sim = self.used()
            self.play(sim, (put(**battery), 1), (put(adapter=False), 5), (put(adapter=True), 4))
            self.assertEqual((sim.running, sim.cleared), (False, False), battery)
        sim = self.used()
        self.play(sim, (put(volts_manual=True, volts=0), 1), (put(adapter=False), 2))
        self.assertTrue(sim.cleared)

    def test_the_adapter_comes_while_the_battery_still_feeds_the_controller(self):
        """So it was in one capture: the battery, the adapter 0.76 s later, and the board powered on by itself."""
        sim = Sim(STRINGS, IMAGE, charge=22, adapter=False)
        sim.advance(0.3)
        self.assertIsNotNone(sim.board)
        self.play(sim, (put(adapter=True), 3))
        self.assertTrue(sim.running)

    def test_the_button_is_faster(self):
        """The chipset must not begin a second start in the middle of the first."""
        for options in (dict(adapter=False), dict(t=1)):
            sim = Sim(STRINGS, IMAGE, charge=60, **{k: v for k, v in options.items() if k != 't'})
            sim.advance(0.6)
            sim.do({'do': 'power', 'seconds': 0.3})
            sim.advance(4)
            self.assertTrue(sim.running, options)
            ups = [e for e in sim.events if e['kind'] == 'chipset' and 'PLTRST#=1' in e['what']]
            self.assertEqual(len(ups), 1, options)

    def test_a_very_long_hold_clears_it(self):
        sim = self.used()
        self.play(sim, ({'do': 'power', 'seconds': 20}, 19))
        self.assertTrue(sim.cleared)
        sim.advance(5)
        self.assertEqual((sim.running, sim.cleared), (True, False))

    def test_all_power_off(self):
        sim = self.play(self.used(), ({'do': 'repower'}, 3))
        self.assertTrue(sim.running)

    def test_a_computer_that_never_runs_saves_nothing(self):
        sim = Sim(STRINGS, IMAGE, charge=60, computer='none')
        sim.advance(3)
        self.assertEqual((sim.running, sim.cleared), (True, True))

    def test_by_hand_and_in_a_saved_run(self):
        sim = self.used()
        self.play(sim, (put(autostart=True), 1))
        self.assertTrue(sim.state()['cleared'])
        self.play(sim, (put(adapter=False), 5), (put(adapter=True), 3))
        self.assertTrue(sim.running)
        saved, again = json.loads(json.dumps(sim.repro())), Sim(STRINGS, IMAGE)
        again.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        again.advance(sim.now)
        self.assertEqual(list(again.events), list(sim.events))

    def test_starting_over_begins_as_chosen(self):
        sim = self.used()
        self.play(sim, ({'do': 'restart'}, 3))
        self.assertTrue(sim.running)


if __name__ == '__main__':
    unittest.main()
