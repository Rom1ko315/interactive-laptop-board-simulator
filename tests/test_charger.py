"""The charger chip by its data sheet: waits, latches, broken parts around it and its words taken apart."""
import unittest

from x415sim.core import bits, evidence, power
from .bench import Sim

from .test_power import PLAIN, seen_pins
from .test_simulator import IMAGE, STRINGS, needs_firmware


def put(**values):
    return {'do': 'set', 'values': values}


class Input(unittest.TestCase):
    """Without firmware: nobody commands the chip, its registers are as after power-on."""

    def wait_for(self, sim, source, longest=12.0):
        begun = sim.now
        while sim.source != source and sim.now - begun < longest:
            sim.advance(0.02)
        self.assertEqual(sim.source, source)
        return sim.now - begun

    def test_first_wait_is_short_the_next_are_long(self):
        sim = Sim(STRINGS, adapter=False)
        sim.advance(1)
        for wait in (0.15, 1.3):
            sim.do(put(adapter=True))
            self.assertEqual((sim.source, sim.mains), ('delay', False))
            self.assertAlmostEqual(self.wait_for(sim, 'ok'), wait, delta=0.03)
            sim.do(put(adapter=False))
            self.assertEqual(sim.source, 'absent')          # it lets go at once
        alone = Sim(STRINGS, adapter=False, battery='none')
        for _ in range(2):                                  # without a battery the chip loses its power every time
            alone.do(put(adapter=True))
            self.assertAlmostEqual(self.wait_for(alone, 'ok'), 0.15, delta=0.03)
            alone.do(put(adapter=False))
            alone.advance(0.1)

    def test_lost_adapter_clears_the_charge_current(self):
        for volts, left in ((10.0, 0), (27.0, 0x0E00)):     # over-voltage does not clear it
            sim = Sim(STRINGS)
            sim.charger.registers[0x14] = 0x0E00
            sim.do(put(source_volts=volts))
            self.assertEqual(sim.charger.registers[0x14], left)

    def test_a_leaking_gate_gives_up_after_seven_tries(self):
        sim = Sim(PLAIN, input_fault='gate_leak')
        self.assertEqual((sim.power.told, sim.mains), (True, False))
        self.assertAlmostEqual(self.wait_for(sim, 'latched'), 7.8, delta=0.1)
        self.assertEqual(seen_pins(sim)['ACDET'], 2.585)
        sim.do(put(input_fault='none'))
        sim.advance(3)
        self.assertEqual(sim.source, 'latched')             # a repair is not enough
        sim.do(put(adapter=False))
        sim.do(put(adapter=True))
        self.wait_for(sim, 'ok')

    def test_what_a_multimeter_shows(self):
        def pins(fault, **options):
            sim = Sim(PLAIN, input_fault=fault, battery='none', **options)         # the measured board: test_power.MeasuredBoard
            return seen_pins(sim)
        self.assertAlmostEqual(pins('jack')['ACDET'], 0.646, 2)
        self.assertIsNone(pins('jack')['REGN'])
        self.assertAlmostEqual(pins('heat')['ACDET'], 1.896, 2)
        self.assertEqual((pins('heat')['REGN'], pins('heat')['ACOK'], pins('heat')['BUS']), (6.0, 0.0, 3.2))
        self.assertEqual((pins('bus_short')['ACDET'], pins('bus_short')['BUS']), (1.64, 0.0))
        self.assertEqual([pins('top_open')[n] for n in ('ACDET', 'REGN', 'ACOK', 'BUS')], [0.0, 0.0, 0.0, 3.2])
        self.assertIsNone(pins('bottom_open')['ACDET'])
        self.assertEqual([pins('acok_open')[n] for n in ('BUS', 'ACOK', 'AC_IN')], [19.0, 0.0, 3.3])
        self.assertEqual((pins('none')['ACDRV'], pins('gate_leak')['ACDRV'], pins('heat')['ACDRV']), (25.0, 'jerks', 'closed'))
        self.assertEqual(pins('switch_short', source_volts=15.0)['BUS'], 14.4)
        self.assertEqual(pins('none', source_volts=15.0)['BUS'], 3.2)

    def test_every_fault_has_words(self):
        for fault in power.FAULTS:
            self.assertIn(fault, STRINGS['ui']['inside']['faults'])
            self.assertIn(fault, STRINGS['ui']['inside']['signs'])
        self.assertEqual(set(seen_pins(Sim(STRINGS))), set(STRINGS['ui']['inside']['pins']))


class Words(unittest.TestCase):
    def rows(self, register, word):
        return {r['bits']: r['text'] for r in bits.decode(STRINGS['bits'], register, word, STRINGS['format'])}

    def test_every_recorded_word_can_be_read(self):
        words = {w for text, _ in evidence.RECORDED.values() for w in text.split() if w[0] in 'WR'}
        for word in words:
            register, value = int(word[1:3], 16), int(word[4:], 16)
            rows = bits.decode(STRINGS['bits'], register, value)
            self.assertTrue(rows, word)
            self.assertNotIn('invalid', ' '.join(r['text'] for r in rows), word)

    def test_meaning(self):
        self.assertEqual(self.rows(0x37, 0x9610)['2'], 'disabled')
        self.assertEqual(self.rows(0x37, 0x9E14)['2'], 'enabled')
        self.assertEqual((self.rows(0x3C, 0x124E)['15–11'], self.rows(0x3C, 0x324E)['15–11']), ('115%', '135%'))
        self.assertEqual(self.rows(0x14, 0x0E00)['12–6'], '3584 mA')
        self.assertEqual(self.rows(0x15, 0x2190)['14–4'], '8592 mV')
        self.assertEqual(self.rows(0x3F, 0x0800)['12–7'], '2048 mA')
        self.assertEqual(self.rows(0x12, 0x0109)['14–13'], 'disabled')
        self.assertEqual(self.rows(0x3D, 0x333F)['15–10'], '6144 mA')
        self.assertEqual(bits.decode(STRINGS['bits'], 0x55, 0), [])

    def test_fields_do_not_overlap_and_lists_are_full(self):
        for register, table in STRINGS['bits'].items():
            seen = set()
            for high, low, _, meaning in table['fields']:
                here = set(range(low, high + 1))
                self.assertFalse(here & seen, register)
                seen |= here
                if isinstance(meaning, list):
                    self.assertEqual(len(meaning), 2 ** (high - low + 1), (register, high))


@needs_firmware
class WithFirmware(unittest.TestCase):
    def on(self, seconds=9.0, **options):
        sim = Sim(STRINGS, IMAGE, **{'charge': 60, 'battery_speed': 0, **options})
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    def test_help_begins_and_ends_at_different_loads(self):
        sim, seen = self.on(), []
        for watts in (35, 37.5, 35, 30):                    # 40, 42.5, 40, 35 W from the adapter, the limit is 38.9: 107 and 93 %
            sim.do(put(cpu_watts=float(watts)))
            sim.advance(0.5)
            seen.append(sim.power.flow.helping)
        self.assertEqual(seen, [False, True, True, False])

    def test_too_much_current_closes_the_input(self):
        sim = self.on(charge=30)
        sim.do(put(shunt_in_manual=True, shunt_in=6000))       # its own sensor is all the chip knows
        sim.advance(1)
        self.assertEqual((sim.source, sim.power.latched, sim.running), ('latched', 'acoc', True))       # the battery goes on
        sim.do(put(shunt_in_manual=False))
        sim.advance(3)
        self.assertEqual(sim.source, 'latched')

    def test_the_firmware_does_not_see_an_adapter_without_the_pull_up(self):
        sim = self.on(input_fault='acok_open')
        self.assertTrue(sim.mains)
        self.assertEqual((sim.board.inputs[1, 0], sim.allowed), (1, False))

    def test_a_dead_bus_stops_the_battery_too(self):
        sim = self.on()
        sim.do(put(input_fault='bus_short'))
        self.assertEqual(sim.status()['code'], 'no_power')

    def test_open_current_limit_stops_the_charge_and_nothing_else(self):
        sim = self.on(input_fault='ilim_open', charge=30)
        self.assertEqual((sim.source, sim.running, round(sim.battery.current)), ('ok', True, 0))

    def test_another_shunt_changes_every_limit(self):
        whole, double = self.on(), self.on(shunt_in_r=20.0, shunt_bat_r=20.0)
        self.assertEqual((round(whole.power.flow.input), round(double.power.flow.input)), (2048, 1024))

    def test_nobody_feeds_the_watchdog(self):
        """The firmware turns it off; with another word there the charge would stop by itself."""
        sim = self.on(charge=30)
        self.assertEqual(sim.charger.registers[0x12] >> 13 & 3, 0)
        sim.charger.registers[0x12] |= 1 << 13
        stopped = []
        for _ in range(30):
            sim.advance(0.2)
            stopped.append(not sim.allowed)
        self.assertTrue(any(stopped))


if __name__ == '__main__':
    unittest.main()
