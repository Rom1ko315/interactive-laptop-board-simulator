"""Too hot: the processor slows down by itself, and as the last measure it stops and takes the power with it. The firmware has no part in either."""
import unittest

from x415sim.core.sim import Sim

from .invariants import put
from .test_simulator import IMAGE, STRINGS, needs_firmware


@needs_firmware
class Heat(unittest.TestCase):
    def on(self, seconds=3.0, **options):
        sim = Sim(STRINGS, IMAGE, charge=60, **options)
        sim.advance(seconds)
        self.assertTrue(sim.running)
        return sim

    def test_with_a_stopped_fan_it_slows_down(self):
        sim = self.on()
        sim.do(put(cpu_watts=29.5, finger_on_fan=True))
        sim.advance(2)
        self.assertAlmostEqual(sim.consumption, 34.5)       # cold, it takes everything
        sim.advance(45)
        self.assertEqual((sim.running, sim.cpu_degrees), (True, 100))
        self.assertAlmostEqual(sim.cpu_draw, 19.9, delta=0.1)
        self.assertAlmostEqual(sim.consumption, sim.cpu_draw + 5)

    def test_with_a_free_fan_it_need_not(self):
        sim = self.on()
        sim.do(put(cpu_watts=15))
        sim.advance(60)
        self.assertLess(sim.cpu_degrees, 100)
        self.assertEqual(sim.cpu_draw, 15)

    def test_the_last_measure(self):
        sim = self.on()
        sim.do(put(heat_from_load=False, cpu_temp=129))
        sim.advance(2)
        self.assertTrue(sim.running)
        sim.do(put(cpu_temp=130))
        sim.advance(2)
        self.assertFalse(sim.running or sim._lit('CORE'))
        self.assertEqual([e['what'] for e in sim.events if e['what'] == 'thermal trip'], ['thermal trip'])
        sim.do({'do': 'power', 'seconds': 0.2})             # still hot: the start ends at once
        sim.advance(3)
        self.assertFalse(sim.running)
        self.assertEqual(len([e for e in sim.events if e['what'] == 'thermal trip']), 2)
        sim.do(put(cpu_temp=50))
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(3)
        self.assertTrue(sim.running)

    def test_from_the_lock_it_cools_down_to_its_limit(self):
        sim = self.on(cpu_watts=40.0, heat_from_load=False, cpu_temp=120)
        sim.do(put(heat_from_load=True, finger_on_fan=True))
        sim.advance(60)
        self.assertEqual(sim.cpu_degrees, 100)


if __name__ == '__main__':
    unittest.main()
