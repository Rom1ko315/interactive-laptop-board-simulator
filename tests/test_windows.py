"""What the firmware itself tells a computer. The model only asks."""
import json
import unittest

from ec_emulator import versions
from .bench import Sim

from .test_simulator import IMAGE, STRINGS, needs_firmware


@needs_firmware
class Windows(unittest.TestCase):
    def on(self, seconds=11.0, **options):
        sim = Sim(STRINGS, IMAGE, **{'charge': 30, 'battery_speed': 0, 'cpu_temp': 57, **options})
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    @staticmethod
    def events(sim, since=0.0):
        return [f"{e['number']:02X}" for e in sim.windows_log if e['kind'] == 'event' and e['t'] > since]

    def after(self, sim, **values):
        at = sim.now
        sim.do({'do': 'set', 'values': values})
        sim.advance(3)
        return self.events(sim, at)

    def test_the_page_says_what_the_battery_said(self):
        sim = self.on()
        page, battery = sim.state()['windows']['page'], sim.battery.device.registers
        self.assertEqual((page['full'], page['design']), (battery[0x10], battery[0x18]))
        self.assertAlmostEqual(page['volts'], battery[0x09], delta=20)
        self.assertAlmostEqual(page['left'], battery[0x0F], delta=5)
        self.assertEqual((page['plugged'], page['state']), (3, 0x42))
        self.assertEqual(page['cpu'], 0 if b'X515EAU' in IMAGE else 57)

    def test_events(self):
        sim = self.on()
        self.assertEqual(self.events(sim), [])
        self.assertEqual(self.after(sim, adapter=False), ['A3', 'A0'])
        self.assertEqual(sim.state()['windows']['page']['plugged'], 2)
        self.assertEqual(self.after(sim, adapter=True), ['A3', 'A0'])
        self.assertEqual(self.after(sim, lid=True)[0], '80')
        self.assertLessEqual({'A1', 'A3'}, set(self.after(sim, battery='none')))
        self.assertLessEqual(set(self.events(sim)), set(STRINGS['ui']['windows']['numbers']))

    def test_without_the_message_nothing_comes(self):
        sim = self.on(acpi=False)
        self.after(sim, adapter=False)
        self.assertEqual((sim.state()['windows']['state'], list(sim.windows_log)), ('none', []))
        self.assertEqual(self.on(computer='bios').state()['windows']['state'], 'none')

    def test_it_ends_with_the_reset(self):
        sim = self.on()
        self.assertEqual(sim.state()['windows']['state'], 'on')
        sim.do({'do': 'os', 'what': 'reboot'})
        sim.advance(1)
        self.assertEqual(sim.state()['windows']['state'], 'loading')
        sim.advance(9)
        self.assertEqual(sim.state()['windows']['state'], 'on')

    def test_another_build_is_not_guessed(self):
        image = bytearray(IMAGE)
        image[-1] ^= 1                          # nobody has seen it, but its code says where the answers are
        self.assertEqual(Sim(STRINGS, bytes(image)).state()['windows']['state'], 'off')
        store = next(a for a, (_, text) in versions._code(bytes(image)).items() if text.startswith('shi') and '+0x9a0]' in text)
        image[store:store + 4] = bytes(4)       # one number goes elsewhere: nothing is shown
        self.assertEqual(Sim(STRINGS, bytes(image)).state()['windows']['state'], 'unchecked')

    def test_a_replay_brings_the_same_events(self):
        sim = self.on()
        self.after(sim, adapter=False)
        saved, other = json.loads(json.dumps(sim.repro())), Sim(STRINGS, IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual(list(other.windows_log), list(sim.windows_log))


if __name__ == '__main__':
    unittest.main()
