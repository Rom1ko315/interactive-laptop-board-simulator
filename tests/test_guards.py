"""What the board does to the controller without asking the firmware, and numbers that were corrected by documents."""
import unittest

from ec_emulator.smbus import START
from .bench import Sim

from .test_simulator import IMAGE, STRINGS, needs_firmware


@needs_firmware
class Guards(unittest.TestCase):
    def on(self, seconds=3.0, **options):
        sim = Sim(STRINGS, IMAGE, charge=60, **options)
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    @staticmethod
    def put(sim, seconds=1.0, **values):
        sim.do({'do': 'set', 'values': values})
        sim.advance(seconds)
        return sim.status()['code']

    def test_sensor_resets_the_controller_until_it_is_cool(self):
        sim = self.on()
        self.assertEqual((sim.limit, sim.status()['code']), (80, 'on'))         # the firmware wrote 80 itself
        self.assertEqual(self.put(sim, 0.1, board_temp=85), 'on')               # three measurements in a row, about 0.2 s
        sim.advance(0.3)
        self.assertEqual((sim.status()['code'], sim.board), ('held_hot', None))
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(2)
        self.assertEqual(sim.status()['code'], 'held_hot')
        self.assertEqual(self.put(sim, board_temp=70), 'standby')

    def test_the_limit_before_the_firmware_wrote_its_own(self):
        sim = Sim(STRINGS, IMAGE, charge=60, board_temp=95)
        sim.advance(1)
        self.assertEqual((sim.limit, sim.status()['code']), (100, 'standby'))
        self.assertEqual(self.put(sim, board_temp=101), 'held_hot')

    def test_broken_output_of_the_sensor(self):
        self.assertEqual(self.put(self.on(), thermal_out='stuck', board_temp=20), 'held_stuck')
        self.assertEqual(self.put(self.on(), thermal_out='open', board_temp=120), 'on')

    def test_button_held_for_long(self):
        sim = self.on()
        sim.do({'do': 'power', 'down': True})
        sim.advance(16.5)
        self.assertNotEqual(sim.status()['code'], 'held_button')
        sim.advance(1)
        self.assertEqual(sim.status()['code'], 'held_button')
        self.assertTrue(sim.cleared)
        sim.do({'do': 'power', 'down': False})
        sim.advance(2)
        self.assertEqual(sim.status()['code'], 'on')        # CMOS was cleared with it, so the adapter starts the laptop

    def test_nobody_at_a_raw_address(self):
        """No answer is bit 20; bit 08 would mean a broken bus."""
        board = self.on().board
        channel = board.smbus.channels[1]
        board.io[channel.base + 3] = 0x55 << 1
        board.smbus._write_control(channel, START | 7 << 2)
        board.run(seconds=0.001)
        self.assertEqual(channel.status & 0x28, 0x20)


if __name__ == '__main__':
    unittest.main()
