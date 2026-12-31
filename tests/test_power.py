"""Values a person sets by hand: what the model does with them and what the firmware really notices."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from x415sim import server
from x415sim.core import battery, board, evidence, proof
from x415sim.core.power import critical
from .bench import Sim
from x415sim.core.values import BadValues, Values

from .test_simulator import IMAGE, STRINGS, needs_firmware


def put(**values):
    return {'do': 'set', 'values': values}


def seen_pins(sim):
    return sim.power.pins(sim.battery, sim.charger.registers)


PLAIN = {**STRINGS, 'board': evidence.as_recorded(STRINGS['board'])}         # the same board before anybody measured it


def measured(**numbers):
    """The strings with these numbers of the board measured and no others: only the data changes."""
    strings = copy.deepcopy(PLAIN)
    for name, value in numbers.items():
        strings['board']['values'][name].update(measured=value, date='2027-01-01')
    return strings


class BoardNumbers(unittest.TestCase):
    def test_expected_until_measured(self):
        values = Values(PLAIN['board'])
        self.assertAlmostEqual(values.adapter_edges[0], 17.64, 2)
        self.assertEqual((values['shunt_input'], values.measured('shunt_input')), (10, False))
        self.assertEqual(values.power_gain, 1.0)

    def test_one_number_in_the_file_is_enough(self):
        sim = Sim(measured(acdet_volts=2.63))
        self.assertEqual((sim.source, seen_pins(sim)['ACDET']), ('ok', 2.63))
        self.assertEqual(Sim(measured(power_volts=1.3)).adc_code, round(1023 * 1.3 / 3.0))
        self.assertEqual((Sim(PLAIN).adc_code, Sim(measured(adc_scale=3.3)).adc_code), (404, 367))
        self.assertEqual(Sim(measured(power_bottom=75)).cfg['r_bottom'], 75)
        self.assertEqual(seen_pins(Sim(measured(regn=5.8, acok=5.8)))['REGN'], 5.8)

    def test_a_saved_run_does_not_depend_on_later_measurements(self):
        saved, other = Sim(PLAIN).repro(), Sim(measured(power_bottom=75, adapter_volts=20))
        other.do({'do': 'replay', 'options': saved['options'], 'actions': []})
        self.assertEqual((other.cfg['r_bottom'], other.cfg['source_volts']), (56, 19))

    def test_nonsense_in_the_file_is_refused(self):
        for bad in (-1, '2.59', True, float('nan')):
            with self.assertRaises(BadValues):
                Values(measured(regn=bad)['board'])
        with self.assertRaises(BadValues):
            Values(measured(shunt_input=0)['board'])

    def test_the_file_describes_a_healthy_board(self):
        """A zero or two numbers that cannot live together are a broken board: they are refused with words."""
        for code, numbers in (('value', dict(regn=0)), ('value', dict(v_3VS=0)), ('far', dict(regn=4)), ('above', dict(acok=6.2, regn=5.8)),
                              ('above', dict(v_3VSUS=3.45)), ('above', dict(v_5VSUS=4.9, v_5VS=5.05)), ('refused', dict(acdet_volts=2.3))):
            with self.assertRaises(BadValues) as caught:
                Values(measured(**numbers)['board'])
            self.assertEqual(caught.exception.args[0], code, numbers)
            STRINGS['errors']['board_' + code].format('file', *caught.exception.args[1:])
        Values(measured(regn=5.9, acok=5.85, v_3VA_DSW=3.35, v_3VSUS=3.34, v_5VSUS=5.1, v_5VS=5.07)['board'])

    def test_a_slip_of_the_pen_gets_one_clear_line(self):
        text = (server.HERE / 'board_values.json').read_text('utf-8')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'v.json'
            for wrong, word in (('"measured": 2,59', 'decimal point'), ('"measured": "2.59"', 'invalid number'), ('"measured": 0', 'is a fault')):
                path.write_text(text.replace('"measured": null', wrong, 1), 'utf-8')
                with self.assertRaises(SystemExit) as caught:
                    server.load_board(STRINGS['errors'], path)
                self.assertIn(word, str(caught.exception))

    @needs_firmware
    def test_the_comparison_does_not_depend_on_measurements(self):
        results = list(evidence.check(measured(acdet_volts=2.5, power_volts=1.4), IMAGE))
        self.assertNotIn('miss', [r['verdict'] for r in results])

    @needs_firmware
    def test_measured_shunt_and_divider_reach_the_firmware(self):
        self.assertEqual(running(measured(shunt_input=20)).power.flow.input, 1024)       # the same word means half the current
        sim = Sim(measured(power_volts=1.42), IMAGE)
        sim.advance(0.3)
        self.assertEqual(sim.charger.registers[0x3F], 0x0C00)       # 65 W


class MeasuredBoard(unittest.TestCase):
    """31 December 2026: multimeter, adapter in, no battery, the laptop works. The numbers here are copied from the notes, not from the file."""
    PINS = dict(INPUT=19.43, BUS=19.35, ACDET=2.626, REGN=6.0, ACOK=4.65, ILIM=1.38)
    RAILS = {'5VSUS': 5.16, '3VA_DSW': 3.38, '1V8SUS': 1.81, '1V2': 1.24}

    def shown(self, sim):
        return {n: p[0] for n, p in sim.state()['power']['pins'].items()}

    @needs_firmware
    def test_a_working_board_shows_what_was_measured(self):
        sim = Sim(STRINGS, IMAGE, battery='none')
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(4)
        self.assertTrue(sim.running)
        self.assertEqual(sim.state()['power']['volts'], 19.66)
        shown, points = self.shown(sim), sim.state()['rails']['points']
        self.assertEqual({n: round(shown[n], 3) for n in self.PINS}, self.PINS)
        self.assertEqual({n: points[n][0][0] for n in self.RAILS}, self.RAILS)

    def test_nothing_is_lost_where_nothing_flows(self):
        for values in (dict(input_fault='heat'), dict(source_volts=15.0), dict(source_volts=27.0)):
            sim = Sim(STRINGS, **values)
            sim.advance(3)
            self.assertEqual((sim.power.open, self.shown(sim)['INPUT']), (False, sim.cfg['source_volts']), values)

    def test_the_chip_still_decides_at_its_own_pins(self):
        """The thresholds of the data sheet belong to the pins. Volts of the adapter follow from them, and the page tells those."""
        taken, lost, high, back = Values(STRINGS['board']).adapter_edges

        def sweep(start, step, word):
            sim, volts = Sim(STRINGS, source_volts=start), start
            sim.advance(3)
            before = self.shown(sim)
            while sim.source != word:
                before, volts = self.shown(sim), round(volts + step, 2)
                sim.do(put(source_volts=volts))
                sim.advance(1.5)
                self.assertTrue(sim.power.steady)
                self.assertLess(abs(volts - start), 4)
            return volts, before, self.shown(sim)
        volts, before, after = sweep(17.0, 0.02, 'ok')
        self.assertTrue(volts - 0.02 <= taken <= volts and before['ACDET'] < 2.4, (volts, taken, before))
        self.assertGreater(after['ACDET'], 2.345)           # under load it falls a little and must not let go
        volts, before, _ = sweep(18.5, -0.02, 'low')
        self.assertTrue(volts <= lost <= volts + 0.02 and 2.345 <= before['ACDET'] < 2.349, (volts, lost, before))
        volts, before, _ = sweep(25.5, 0.02, 'high')
        self.assertTrue(volts - 0.02 <= high <= volts and 25.97 < before['VCC'] <= 26, (volts, high, before))
        volts, before, _ = sweep(27.0, -0.02, 'ok')
        self.assertTrue(volts <= back <= volts + 0.02 and 24 <= before['VCC'] < 24.03, (volts, back, before))

    def test_ilim_stops_the_converter_below_its_threshold(self):
        for volts, moves in ((1.38, True), (0.13, True), (0.12, False), (0.0, False)):
            sim = Sim(STRINGS, charge=50)
            sim.advance(2)
            sim.power.ilim = lambda v=volts: v
            self.assertEqual(sim.power.may_convert(sim.now, sim.charger.registers), moves, volts)

    def test_broken_parts_are_still_broken(self):
        def after(fault):
            sim = Sim(STRINGS, battery='none', input_fault=fault)
            sim.advance(3)
            return sim, self.shown(sim)
        sim, shown = after('acok_open')
        self.assertEqual((shown['ACOK'], shown['BUS'], sim.power.told), (0.0, 19.35, False))
        sim, shown = after('ilim_open')
        self.assertEqual((shown['ILIM'], shown['ACOK'], sim.power.may_convert(sim.now, sim.charger.registers)), (0.0, 4.65, False))
        for fault, volts in (('jack', 0.66), ('heat', 1.95), ('bus_short', 1.70), ('top_open', 0.0)):      # the first three are told by the page
            sim, shown = after(fault)
            self.assertEqual((sim.source, shown['ACOK'], sim.power.open), ('low', 0.0, False), fault)
            self.assertAlmostEqual(shown['ACDET'], volts, delta=0.01, msg=fault)

    def test_a_part_of_the_way_is_measured(self):
        self.assertEqual(Values(measured(adapter_volts=19.5)['board']).losses, (0.0, 0.0))
        self.assertEqual(Values(measured(charger_volts=18.9)['board']).losses, (0.0, 0.0))
        self.assertAlmostEqual(sum(Values(measured(adapter_volts=19.5, charger_volts=19.4, bus_volts=19.2)['board']).losses), 0.3, 6)
        with self.assertRaises(BadValues) as caught:
            Values(measured(adapter_volts=19.4, charger_volts=19.5)['board'])
        self.assertEqual(caught.exception.args[0], 'above')

    def test_the_times_in_the_code_are_those_of_the_file(self):
        times = Values(PLAIN['board']).table('t_')
        self.assertEqual({n: v for n, v in board.TIMES.items() if n in times}, {n: v for n, v in times.items() if n in board.TIMES})
        self.assertLessEqual({'t_espi', 't_autostart'}, set(board.TIMES))


class OnePort(unittest.TestCase):
    def test_a_second_server_is_refused(self):
        first = server.Server(('127.0.0.1', 0), server.Handler)
        try:
            with self.assertRaises(OSError):
                server.Server(first.server_address, server.Handler).server_close()
        finally:
            first.server_close()


class Adapter(unittest.TestCase):
    def test_window_with_a_gap(self):
        sim, seen = Sim(PLAIN, source_volts=0.0), []
        for volts in (17.5, 17.7, 17.4, 17.1, 19, 26.1, 26.4, 24.5, 24.2, 0):
            sim.do(put(source_volts=float(volts)))
            sim.advance(1.5)                    # the chip waits before it believes
            seen.append(sim.source)
        self.assertEqual(seen, ['low', 'ok', 'ok', 'low', 'ok', 'ok', 'high', 'high', 'ok', 'low'])

    def test_pins_of_the_charger(self):
        def pins(**options):
            shown = seen_pins(Sim(PLAIN, **options))
            return [shown[n] for n in ('ACDET', 'REGN', 'ACOK')]
        self.assertEqual(pins(), [2.585, 6.0, 6.0])
        self.assertEqual(pins(adapter=False), [0.0, 0.0, 0.0])
        self.assertEqual(pins(source_volts=15.0)[2], 0.0)

    def test_percent_of_prochot(self):
        self.assertEqual([critical(w) for w in (0x124E, 0x324E, 0x4A54)], [115, 135, 150])

    def test_old_runs_open(self):
        sim = Sim(STRINGS)
        sim.do({'do': 'replay', 'options': {'load': 40}, 'actions': [[0, put(load=3)]]})
        self.assertEqual((sim.cfg['cpu_watts'], sim.cfg['rest_watts'], sim.initial['cpu_watts']), (0, 3, 35))


class Guard(unittest.TestCase):
    def status(self, **values):
        one = battery.Battery({**Sim(STRINGS).cfg, **values})
        one.awake = 5.0
        one.publish()
        return one.device.registers[0x16] & 0xD810, one.asked[0]

    def test_bits_of_the_standard(self):
        self.assertEqual(self.status(), (0, 0x140))
        self.assertEqual(self.status(battery_temp=61), (0x5000, 0))
        self.assertEqual(self.status(battery_temp=-1), (0x4000, 0))
        self.assertEqual(self.status(cells_manual=True, cell1=4450, cell2=3800), (0xC000, 0))
        self.assertEqual(self.status(cells_manual=True, cell1=2700, cell2=3800)[0], 0x0810)
        self.assertEqual(self.status(battery_temp=61, battery_guard=False), (0, 0x140))

    def test_cells_apart(self):
        one = battery.Battery({**Sim(STRINGS).cfg, 'cells_manual': True, 'cell1': 4000, 'cell2': 3500})
        r = one.device.registers
        self.assertEqual((r[0x3F], r[0x3E], r[0x09]), (4000, 3500, 7500))


def running(strings=STRINGS, seconds=9.0, **options):
    sim = Sim(strings, IMAGE, **{'charge': 60, 'battery_speed': 0, **options})
    sim.advance(1)
    sim.do({'do': 'power', 'seconds': 0.2})
    sim.advance(seconds)
    return sim


@needs_firmware
class Noticed(unittest.TestCase):
    """The answers of the firmware itself. Nothing here is written into the simulator."""
    UNPLUGGED = ['3D=333F', '12=0108', '12=0109', '37=9610', '3C=124E']

    def after(self, sim, seconds=9.5, **values):
        sim.do(put(**values))
        sim.advance(seconds)
        seen = sim.state()['noticed']
        return seen[next(iter(values))]

    def test_adapter_volts(self):
        for volts in (15.0, 27.0):
            seen = self.after(running(), source_volts=volts)
            self.assertEqual((seen['words'], seen['pins'][0]), (self.UNPLUGGED, ['D1', 0]))
        self.assertEqual(self.after(running(), source_volts=20.0)['words'], [])

    def test_adapter_volts_without_a_battery(self):
        sim = running(battery='none')
        sim.do(put(source_volts=10.0))
        self.assertEqual((sim.status()['code'], sim.cleared), ('no_power', True))
        sim.do(put(source_volts=19.0))
        sim.advance(2.3)
        self.assertEqual(sim.status()['code'], 'on')        # nothing has kept CMOS, so the adapter starts the laptop

    def test_power_follows_the_volts(self):
        low, high = running(source_volts=18.0), running(source_volts=21.0)
        self.assertEqual((round(low.power.flow.input), round(high.power.flow.input)), (2048, 2048))
        self.assertGreater(high.battery.current, low.battery.current + 350)

    def test_weak_adapter(self):
        sim = running(battery='none')
        sim.do(put(source_manual=True, source_watts=5.0))
        sim.advance(0.5)
        self.assertEqual((sim.source, sim.status()['code'], sim.power.trips), ('tripped', 'no_power', 1))
        seen = set()                            # nothing keeps CMOS, so each time the adapter starts the laptop and gives in again
        for _ in range(100):
            sim.advance(0.1)
            seen.add(sim.status()['code'])
        self.assertLessEqual({'standby', 'no_power'}, seen)
        self.assertGreater(sim.power.trips, 1)

    def test_battery_helps_only_when_the_firmware_allows_it(self):
        for charge, helps in ((60, True), (30, False)):
            sim = running(charge=charge)
            sim.do(put(cpu_watts=55.0))
            sim.advance(3)
            power = sim.state()['power']
            self.assertEqual((power['helping'], power['battery'] < -1000), (helps, helps), charge)
            self.assertEqual('ICRIT' in power['prochot'], not helps)

    def test_weak_adapter_with_a_battery(self):
        sim, states = running(), set()
        sim.do(put(source_manual=True, source_watts=10.0))
        for _ in range(100):
            sim.advance(0.1)
            states.add((sim.source, sim.running))
        self.assertEqual(states, {('ok', True), ('tripped', True), ('delay', True)})         # the battery carries it over every gap

    def test_prochot_on_battery_watches_only_the_battery(self):
        sim = running(adapter=False)
        sim.do(put(cpu_watts=55.0))
        sim.advance(2)
        self.assertEqual(sim.power.prochot, ['IDCHG'])

    def test_proof_tells_a_reaction_from_a_coincidence(self):
        def ask(**values):
            sim = running()
            sim.do(put(cpu_temp=52))
            sim.do(put(**values))
            sim.advance(3)
            return proof.ask(STRINGS, IMAGE, json.loads(json.dumps(sim.repro())), next(iter(values)))
        same = ask(rest_watts=6.0)
        self.assertEqual((same['more'], same['pins_more'], same['same']), ([], [], True))
        hot = ask(battery_temp=65)
        self.assertEqual((hot['more'], hot['same']), (['12=0109'], False))
        off = ask(source_volts=15.0)
        self.assertEqual(off['more'][:5], self.UNPLUGGED)

    def test_proof_takes_the_whole_drag_and_nothing_else(self):
        drag = [[10, put(volts=1)], [500, put(volts=2)], [510, put(volts=3)], [520, put(volts=4)], [530, put(lid=True)]]
        self.assertEqual(proof.last_change(drag, 'volts'), (1, 4))
        self.assertIsNone(proof.last_change(drag, 'charge'))

    def test_proof_blames_only_the_value_in_question(self):
        """Several values in one action: found by an outside review, the watts got the blame for the heat of the battery."""
        def ask(name, **values):
            sim = running()
            sim.do(put(cpu_temp=52))
            sim.do(put(**values))
            sim.advance(3)
            return proof.ask(STRINGS, IMAGE, json.loads(json.dumps(sim.repro())), name)
        both = dict(rest_watts=6.0, battery_temp=65)
        watts, heat = ask('rest_watts', **both), ask('battery_temp', **both)
        self.assertEqual((watts['more'], watts['less'], watts['same']), ([], [], True))
        self.assertEqual((heat['more'], heat['same']), (['12=0109'], False))

    def test_what_stays_when_one_value_is_left_out(self):
        two = put(cell1=3500, cell2=3600, cells_manual=True)
        self.assertEqual(proof.left_out(two, 'cell1')['values'], dict(cell2=3600, cells_manual=True))
        self.assertIsNone(proof.left_out(two, 'cells_manual'))
        self.assertEqual(proof.left_out(put(volts=7000, volts_manual=True, lid=True), 'volts')['values'], dict(lid=True))
        self.assertIsNone(proof.left_out(put(volts=7000), 'volts'))
        self.assertIsNone(proof.left_out({'do': 'move', 'name': 'volts', 'value': 7000}, 'volts'))

    def test_a_saved_run_names_the_numbers_of_its_board(self):
        mine, same, other = (Sim(board).repro()['board'] for board in (PLAIN, PLAIN, measured(adapter_volts=20.0)))
        self.assertEqual((mine == same, mine == other), (True, False))
        self.assertEqual(STRINGS['board']['fingerprint'], Sim(STRINGS).repro()['board'])

    def test_nobody_reads_the_status_of_prochot(self):
        sim = running(charge=30)
        sim.do(put(cpu_watts=60.0))
        sim.advance(6)
        self.assertTrue(sim.charger.registers[0x3A])
        self.assertNotIn(0x3A, [e['reg'] for e in sim.streams['charger'] if e['kind'] == 'R'])

    def test_own_charge_current(self):
        sim = running(charge_manual=True, charge_current=1000)
        self.assertEqual((sim.charger.registers[0x14], round(sim.battery.current), sim.battery.device.registers[0x0A]), (0x0E00, 1000, 1000))
        fast = running(charge_manual=True, charge_current=4000, battery_speed=60, battery_guard=False, seconds=20)
        self.assertGreater(fast.battery.charge, 60 + 4000 * 14 * 60 / 36 / 4027)

    def test_lying_shunts(self):
        sim = running()
        sim.do(put(shunt_in_manual=True, shunt_in=5000))
        sim.advance(3)
        self.assertLessEqual(sim.battery.current, 0)                # the charger believes and stops charging
        sim = running()
        sim.do(put(shunt_bat_manual=True, shunt_bat=8000))
        sim.advance(3)
        self.assertLess(abs(sim.battery.current), 10)

    def test_an_honest_sensor_never_looks_like_a_liar(self):
        sim = running(seconds=1)
        for _ in range(20):
            sim.advance(0.2)
            power = sim.state()['power']
            self.assertEqual((power['battery'], power['input']), (power['sensed_battery'], power['sensed_input']))

    def test_battery_that_lies_about_its_current(self):
        def slows(milliamps):
            sim = running(adapter=False, gauge_manual=True, gauge=-milliamps, seconds=14)
            return any(e['kind'] == 'output' and e['what'] == 'E7' and not e['level'] for e in sim.events)
        self.assertEqual((slows(4000), slows(4500)), (False, True))

    def test_battery_values(self):
        for values, words in ((dict(battery_temp=65), ['12=0109']), (dict(battery_temp=-5), ['12=0109']),
                              (dict(cell1=4450, cells_manual=True, cell2=3850), ['12=0109'])):
            self.assertEqual(self.after(running(), **values)['words'], words, values)
        for values in (dict(battery_temp=65), dict(volts=8400, volts_manual=True), dict(volts=6000, volts_manual=True)):
            seen = self.after(running(battery_guard=False), **values)
            self.assertEqual((seen['words'], seen['read']), ([], True), values)
        seen = self.after(running(), ask_current=1500, ask_voltage=8400, ask_manual=True)
        self.assertEqual(seen['words'], ['14=05C0', '15=20D0'])

    def test_empty_cell_does_not_feed_the_laptop(self):
        sim = running(adapter=False)
        sim.do(put(cells_manual=True, cell1=2700, cell2=3800))
        self.assertEqual(sim.status()['code'], 'no_power')

    def test_processor_temperature(self):
        seen = self.after(running(), cpu_temp=99)
        if b'X515EAU' in IMAGE:
            self.assertEqual((seen['pins'], seen['read']), ([], False))     # this build does not ask here
        else:
            self.assertEqual((seen['pins'], seen['read']), ([['E7', 0]], True))

    def test_heat_from_the_load_only_when_asked(self):
        self.assertEqual(running(cpu_watts=30.0).cpu_degrees, 52)
        self.assertGreater(running(cpu_watts=30.0, heat_from_load=True, seconds=30).cpu_degrees, 60)

    def test_new_fields_travel_with_the_run(self):
        sim = running(PLAIN)
        for values in (dict(source_volts=18.5), dict(charge_manual=True, charge_current=700), dict(cells_manual=True, cell1=4000, cell2=3900),
                       dict(gauge_manual=True, gauge=-300), dict(cpu_watts=20.5, rest_watts=3.0, heat_from_load=True)):
            sim.do(put(**values))
            sim.advance(1)
        saved, other = json.loads(json.dumps(sim.repro())), Sim(measured(adapter_volts=20.0), IMAGE)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual((other.executed, other.cfg, other.state()['power']), (sim.executed, sim.cfg, sim.state()['power']))


if __name__ == '__main__':
    unittest.main()
