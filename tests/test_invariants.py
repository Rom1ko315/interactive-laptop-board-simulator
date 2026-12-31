"""The laws of tests/invariants.py over every single trouble and a fixed choice of pairs. All pairs: python -m tests.full"""
import itertools
import random
import unittest
import zlib

from .bench import Sim

from .invariants import cases, put, violations
from .test_simulator import IMAGE, STRINGS, needs_firmware

SLICES = (0.02, 0.3, 1.3)
BUTTON = 1.0                # s: for its first 0.65 s the firmware is busy with the battery and misses the button


def boot(charge=55, seconds=1.0, **options):
    sim = Sim(STRINGS, IMAGE, charge=charge, battery_speed=0, **options)
    sim.advance(BUTTON)
    sim.do({'do': 'power', 'seconds': 0.2})
    sim.advance(seconds)
    assert sim.running or seconds < 1
    return sim


def run(actions, slices=SLICES):
    """-> {slice: broken laws} after these actions on a running laptop."""
    sim, bad, since = boot(), {}, 0.0
    for action in actions:
        sim.do(action)
    found = violations(sim)
    if found:
        bad['at once'] = found
    for wait in slices:
        sim.advance(wait)
        since += wait
        found = violations(sim, since)
        if found:
            bad[round(since, 2)] = found
    return bad


@needs_firmware
class Laws(unittest.TestCase):
    def check(self, chosen):
        for name, actions in chosen:
            with self.subTest(name):
                self.assertEqual(run(actions), {})

    def test_whole_board_is_as_it_should_be(self):
        for charge in (30, 55):
            sim, begun = boot(charge, 0.0), 0.0
            for wait in (0.0, 1.4, 3.0, 8.0):
                sim.advance(wait)
                self.assertEqual(violations(sim, whole=True), [], (charge, sim.now))
            for values in (dict(adapter=False), dict(adapter=True), dict(source_volts=17.4), dict(source_volts=19.0)):
                sim.do(put(**values))
                sim.advance(3)
                self.assertEqual(violations(sim, 3.0, whole=True), [], (charge, values))
                sim.advance(4)
                self.assertEqual(violations(sim, 7.0, whole=True), [], (charge, values))

    # every single trouble, in five parts that can run side by side
    def test_single_troubles_1(self):
        self.check(sorted(cases().items())[0::5])

    def test_single_troubles_2(self):
        self.check(sorted(cases().items())[1::5])

    def test_single_troubles_3(self):
        self.check(sorted(cases().items())[2::5])

    def test_single_troubles_4(self):
        self.check(sorted(cases().items())[3::5])

    def test_single_troubles_5(self):
        self.check(sorted(cases().items())[4::5])

    def test_what_windows_reads_1(self):
        self.check_windows('no adapter', 'silent', 'no battery', '60 W', 'input gate_leak')

    def test_what_windows_reads_2(self):
        self.check_windows('input ilim_open', 'low cell', 'gauge lies', '15 V', 'rail 5VS dead')

    def check_windows(self, *names):
        """Long runs: the page is there only eight seconds after the start and needs some more to become new."""
        for name in names:
            with self.subTest(name):
                sim = boot(seconds=11.0)
                self.assertTrue(sim.state()['windows']['page'])
                for action in cases()[name]:
                    sim.do(action)
                for since in (2.0, 7.0, 9.0):
                    sim.advance(since - (0.0 if since == 2.0 else 2.0 if since == 7.0 else 7.0))
                    self.assertEqual(violations(sim, since), [], since)
                self.assertTrue(sim.state()['windows']['page'])

    def test_some_pairs(self):
        every = sorted(cases().items())
        seed = zlib.crc32(IMAGE)                    # always the same pairs for one firmware, others for another
        pairs = random.Random(seed).sample(list(itertools.combinations(every, 2)), 16)
        self.check((f'{a} + {b}', x + y) for (a, x), (b, y) in pairs)

    def test_troubles_before_the_start(self):
        for name, actions in random.Random(zlib.crc32(IMAGE)).sample(sorted(cases().items()), 12):
            with self.subTest(name):
                sim = Sim(STRINGS, IMAGE, charge=55)
                for action in actions:
                    sim.do(action)
                sim.advance(BUTTON)
                sim.do({'do': 'power', 'seconds': 0.2})
                sim.advance(1.6)
                self.assertEqual(violations(sim, 1.6), [])


if __name__ == '__main__':
    unittest.main()
