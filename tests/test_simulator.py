"""python -m unittest. With X415SIM_FIRMWARE=file the tests that need a real firmware run too."""
import io
import json
import os
import pathlib
import re
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

from x415sim import server
from x415sim.core import evidence, images, lab, why
from x415sim.core.actions import BadAction
from .bench import Sim
from x415sim.core.wiring import LINES, Wiring

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORDS = server.load_words()
STRINGS = WORDS['en']
PATH = os.environ.get(server.ENVIRONMENT, '').split(os.pathsep)[0]


def firmware():
    with open(PATH, 'rb') as file:
        return images.extract(os.path.basename(PATH), file.read())[0]['image']


IMAGE = firmware() if PATH else None
needs_firmware = unittest.skipUnless(IMAGE, f'no firmware: set {server.ENVIRONMENT}')


class Lines(unittest.TestCase):
    def test_cut_short_and_pull(self):
        w = Wiring()
        self.assertEqual(w.at_pin('I2', 0), 0)
        w.set('I2', cut='far')
        self.assertEqual(w.at_pin('I2', 0), 1)          # the pull-up stays
        w.set('I2', cut='pin')
        self.assertIsNone(w.at_pin('I2', 0))            # hangs, nothing is invented
        w.set('I2', short='gnd')
        self.assertEqual(w.at_pin('I2', 1), 0)
        self.assertTrue(w.set('E0', short='gnd') and w.fight('E0', 1) and not w.fight('E0', 0))
        self.assertFalse(w.set('SDA_battery', short='gnd') or w.set('X9', cut='pin') or w.set('ADC', mode='late'))

    def test_bus_states(self):
        for change, state in ((dict(line='SDA', short='gnd'), 'sda_low'), (dict(line='SCL', short='gnd'), 'scl_low'),
                              (dict(line='SDA', short='next'), 'joined'), (dict(line='SCL', short='vcc'), 'no_clock'),
                              (dict(line='SDA', cut='pin'), 'nobody'), (dict(line='SDA', cut='pin', hang=0), 'sda_low')):
            w = Wiring()
            w.set(change.pop('line'), **change)
            self.assertEqual(w.bus()[0], state)

    def test_matrix(self):
        w = Wiring()
        w.set('KSI6', cut='pin')
        self.assertEqual(w.matrix({(6, 6), (6, 4)}), {(6, 4)})
        w.set('KSI6')
        w.set('KSI3', short='next')
        self.assertEqual(w.matrix({(5, 3)}), {(5, 3), (5, 4)})


class Files(unittest.TestCase):
    def fake(self):
        body = bytearray(images.EC_SIZE)
        body[images.NAME_OFFSET:images.NAME_OFFSET + 16] = b'ITE8226-EC-V0.00'
        return bytes(body)

    def test_zip_with_a_path_outside(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, 'w') as archive:
            archive.writestr('../../evil.bin', b'\0' * 0x800 + self.fake())
        found = images.extract('a.zip', packed.getvalue())[0]
        self.assertEqual((found['file'], found['offset']), ('evil.bin', 0x800))

    def test_tail_of_a_programmer(self):
        found = images.extract('d.bin', b'\xff' * 0x20000 + self.fake() + b'\0' * images.PROGRAMMER_TAIL)[0]
        self.assertEqual((found['tail'], found['offset']), (True, 0x20000))

    def test_refusals(self):
        def code(data):
            with self.assertRaises(images.NotFound) as caught:
                images.extract('x', data)
            return caught.exception.args[0]
        self.assertEqual(code(b'\xff' * 0x30000), 'no_ec')
        self.assertEqual(code(self.fake()[:0x1000]), 'cut')
        self.assertEqual(code(b'PK\x03\x04 not a zip'), 'bad_zip')
        limit, images.MAX_FILE = images.MAX_FILE, 1000
        try:
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('bomb', b'\0' * 100_000)
            self.assertEqual(code(packed.getvalue()), 'big_zip')
        finally:
            images.MAX_FILE = limit

    def test_wrong_core_is_shown_not_hidden(self):
        taken = lab.Lab(STRINGS).take('x', self.fake()[:0] + b'\x02\x30' + self.fake()[2:])
        self.assertTrue(taken['ok'])
        self.assertFalse(taken['found'][0]['verdict'].startswith('runs'))


class Words(unittest.TestCase):
    def test_every_signal_has_its_words(self):
        for line in LINES:
            self.assertIn(line, STRINGS['names']['signals'])
        for name, signal in STRINGS['names']['signals'].items():
            self.assertIn(signal['source'], STRINGS['names']['sources'], name)
            self.assertEqual(signal['source'] in ('board', 'net'), signal['real'] is not None, name)

    def test_nothing_private_or_foreign_inside(self):
        bad = re.compile(r'\b[A-Z]:\\\\?\w+\\|\b(?:PU|PR|PQ|PC|PD|PL|PRS|PRF|PSL|SL|PJP|VT)\d{3,5}\b|06037-|60NB0')
        for path in ROOT.rglob('*'):
            if path.suffix in ('.py', '.js', '.json', '.md', '.html', '.css') and path.name != 'test_simulator.py':
                self.assertIsNone(bad.search(path.read_text('utf-8')), path.name)
            self.assertNotIn(path.suffix.lower(), ('.bin', '.zip', '.cap', '.rom'), path.name)

    def test_the_answers_are_not_written_into_the_simulator(self):
        for path in (ROOT / 'x415sim').rglob('*.py'):
            if path.name != 'evidence.py':
                self.assertNotRegex(path.read_text('utf-8').upper(), '9E14|324E|333B|C919', path.name)


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.Handler.driver = server.Driver(WORDS)
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = server.Handler.port = cls.http.server_address[1]
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def ask(self, path, body=None, **headers):
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}{path}', body, headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_page_without_firmware(self):
        self.assertEqual(self.ask('/')[0], 200)
        self.assertEqual(json.loads(self.ask('/api/state')[1])['status']['code'], 'no_image')

    def test_only_our_own_page(self):
        self.assertEqual(self.ask('/api/state', Host='evil.example')[0], 403)
        self.assertEqual(self.ask('/api/do', b'{"do":"pause"}')[0], 403)
        self.assertEqual(self.ask('/api/do', b'{"do":"pause"}', **{'X-Simulator': '1'})[0], 200)
        self.assertEqual(self.ask('/api/do', b'{"do":"__init__"}', **{'X-Simulator': '1'})[0], 400)
        self.assertEqual(self.ask('/../run.py')[0], 404)

    def test_stranger_file(self):
        reply = json.loads(self.ask('/api/upload?name=a.bin', b'\0' * 5000, **{'X-Simulator': '1'})[1])
        self.assertEqual((reply['ok'], reply['code']), (False, 'no_ec'))


@needs_firmware
class Firmware(unittest.TestCase):
    def on(self, *damage, charge=30, seconds=4.0, **options):
        sim = Sim(STRINGS, IMAGE, charge=charge, **options)
        for line, state in damage:
            sim.do({'do': 'wire', 'line': line, **state})
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    @staticmethod
    def words(sim, kinds='W'):
        return [f"{e['reg']:02X}={e['word']:04X}" for e in sim.streams['charger'] if e['kind'] in kinds]

    @staticmethod
    def count(sim, who, kind=None, since=0):
        return sum(e['count'] for e in sim.streams['all'] if e['who'] == who and e['t'] >= since and (not kind or e['kind'] == kind))

    def test_recordings(self):
        for result in evidence.check(STRINGS, IMAGE):
            own = result['id'] == 'keys' and b'X415EA' in IMAGE             # with its own firmware the letters are right
            with self.subTest(result['id']):
                self.assertEqual(result['verdict'], 'expected' if own else 'match')
                self.assertEqual(result['sim'], list('ghtwo') if own else result['board'])

    def test_the_step_only_the_foreign_firmware_makes(self):
        result, foreign = evidence.step(STRINGS, IMAGE), b'X515EAU' in IMAGE
        self.assertEqual((result['verdict'], 'B18' in result['sim'], 'W14=0900' in result['sim']), ('match' if foreign else 'expected', foreign, foreign))
        for t in result['times']:
            self.assertAlmostEqual(t['sim'], t['board'], delta=0.02)

    def test_a_press_while_the_firmware_is_busy_with_the_battery(self):
        """Found together with the time of the chipset; the real board was never asked."""
        for at, running in ((0.5, False), (0.8, True)):
            sim = Sim(STRINGS, IMAGE, charge=60)
            sim.advance(at)
            sim.do({'do': 'power', 'seconds': 0.2})
            sim.advance(3)
            self.assertEqual(sim.running, running, at)

    def test_same_actions_same_run(self):
        one, two = self.on(), self.on()
        self.assertEqual(one.executed, two.executed)
        again = Sim(STRINGS, IMAGE)
        saved = json.loads(json.dumps(one.repro()))
        again.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        again.advance(one.now)
        self.assertEqual(again.executed, one.executed)

    def test_sensor_cut_off(self):
        sim = self.on(('SDA_sensor', dict(cut='pin')))
        self.assertEqual(self.count(sim, 'temperature', 'R'), 0)
        self.assertGreater(self.count(sim, 'temperature', 'N'), 0)
        self.assertEqual(sim.status()['code'], 'on')

    def test_battery_cut_off_is_the_recorded_silent_battery(self):
        sim = self.on(('SDA_battery', dict(cut='pin')))
        self.assertIn('14=0100 15=20D0', ' '.join(self.words(sim)))
        self.assertGreater(self.count(sim, 'battery', 'N'), 500)

    def test_grounded_data_line(self):
        sim = self.on(('SDA', dict(short='gnd')))
        self.assertEqual(self.count(sim, 'charger'), 0)
        self.assertEqual(sim.status()['code'], 'on')

    def test_no_all_system_power_good(self):
        for state in (dict(short='gnd'), dict(mode='absent')):
            sim = self.on(('I2', state))
            self.assertEqual((sim.status()['stage'], sim.running), (0x56, False))
        sim.do({'do': 'wire', 'line': 'I2'})
        sim.advance(2)
        self.assertEqual(sim.status()['code'], 'on')

    def test_late_signal(self):
        sim = self.on(('I2', dict(mode='late', value=2500)), seconds=2)
        self.assertEqual(sim.status()['stage'], 0x56)
        sim.advance(2)
        self.assertEqual(sim.status()['code'], 'on')

    def typed(self, sim, keys, keyboard):
        sim.do({'do': 'set', 'values': {'keyboard': keyboard}})
        for key in keys:
            sim.do({'do': 'key', 'name': key})
            sim.advance(0.3)
        return sim.decoder.text

    def test_keyboard_rows(self):
        own = '15' if 'X515' in (images.VERSION.search(IMAGE).group().decode()) else '14'
        self.assertEqual(self.typed(self.on(), 'GHTWO', own), 'ghtwo')
        from x415sim.core.keyboard import LAYOUTS
        row = LAYOUTS[own]['G'][1]
        silent = [k for k in 'GHTWO' if LAYOUTS[own][k][1] == row]
        text = self.typed(self.on((f'KSI{row}', dict(cut='pin'))), 'GHTWO', own)
        self.assertEqual(text, ''.join(k.lower() for k in 'GHTWO' if k not in silent))
        shorted = self.typed(self.on((f'KSI{row}', dict(short='next'))), 'G', own)
        self.assertIn('g', shorted)
        self.assertGreater(len(shorted), 1)

    def test_every_key_prints_itself_or_what_the_board_printed(self):
        own = '15' if b'X515' in IMAGE else '14'
        keys = lab.run_for_compare(STRINGS, IMAGE, own)['keys']
        self.assertEqual({k: v for k, v in keys.items() if v != k}, {'Fn': None})       # it says nothing to the computer
        if b'X515EAU' in IMAGE:                 # seen on the real board with this foreign firmware and the 14 inch keyboard
            seen = {'Down': 'Num 6', 'Left': 'Num .', 'Right': 'Num *', 'Esc': 'F8', 'Enter': '1', 'N': 'Space'}
            keys = lab.run_for_compare(STRINGS, IMAGE, '14')['keys']
            self.assertEqual({k: keys[k] for k in seen}, seen)

    def test_mended_board_says_the_same_words(self):
        sim = Sim(STRINGS, IMAGE, charge=30)
        for line in LINES:
            sim.do({'do': 'wire', 'line': line, 'cut': 'pin'})
        sim.do({'do': 'answer', 'device': 'battery', 'delay': 20, 'set': {'0D': 5}})
        sim.advance(1.5)
        self.assertEqual(self.count(sim, 'charger', 'W'), 0)
        broken = sim.wiring
        sim.do({'do': 'wire', 'mend': 'all'})
        sim.do({'do': 'repower'})                   # the same wiring object, only mended: nothing is made anew
        self.assertIs(sim.board.wiring, broken)
        since = sim.now
        sim.battery.charge, sim.battery.awake = 30.0, 0.0
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(4)
        whole = self.on()
        self.assertEqual([e['bytes'] for e in sim.streams['charger'] if e['t'] >= since], [e['bytes'] for e in whole.streams['charger']])

    def test_button_with_the_battery_only(self):
        sim = Sim(STRINGS, IMAGE, adapter=False, charge=60)
        sim.advance(4)
        self.assertEqual(sim.status()['code'], 'released')
        for seconds in (0.2, 1.0):
            sim.do({'do': 'power', 'seconds': seconds})
            sim.advance(5)
            self.assertEqual(sim.status()['code'], 'on', seconds)
            sim.do({'do': 'os', 'what': 'shutdown'})
            sim.advance(12)
            self.assertEqual(sim.status()['code'], 'released', seconds)

    def test_device_that_lies_or_is_late(self):
        def reads(sim, since):
            return [e for e in sim.streams['battery'] if e['reg'] == 0x0D and e['t'] > since]
        sim = self.on()
        sim.do({'do': 'answer', 'device': 'battery', 'set': {'0D': 5}})
        at = sim.now
        sim.advance(3)
        self.assertEqual({e['word'] for e in reads(sim, at)}, {5})
        sim.do({'do': 'answer', 'device': 'battery', 'delay': 8})
        at = sim.now
        sim.advance(3)
        late = [e['t'] for e in sim.streams['battery'] if e['t'] > at]
        self.assertGreater(min(b - a for a, b in zip(late, late[1:])), 0.008)
        self.assertEqual({e['word'] for e in reads(sim, at)}, {30})
        sim.do({'do': 'wire', 'mend': 'all'})
        self.assertEqual((sim.answers, set(sim.board.delays.values())), ({}, {0}))

    def test_changed_key(self):
        """One byte of the key table, on the run and without a reset."""
        from x415sim.core.keyboard import LAYOUTS
        own = '15' if b'X515' in IMAGE else '14'
        sim, table = self.on(), None
        table = sim.image_info['addresses']['key_table']
        (c, r), (c2, r2) = LAYOUTS[own]['G'], LAYOUTS[own]['A']
        sim.do({'do': 'poke', 'address': table + 16 * r + c, 'bytes': sim.memory(table + 16 * r2 + c2, 1)})
        self.assertEqual(self.typed(sim, 'G', own), 'a')

    def test_who_decided_and_a_changed_byte(self):
        answer = why.ask(STRINGS, IMAGE, 'charge')
        self.assertEqual((answer['edge'], answer['compare']['number']), (41, 41))
        byte = answer['compare']['byte']
        sim = self.on(charge=38, battery_speed=0)
        sim.do({'do': 'poke', 'address': byte, 'bytes': [45]})          # on the run, without a reset
        for charge, changed in ((44, False), (45, True)):
            sim.do({'do': 'set', 'values': {'charge': charge}})
            sim.advance(3)
            self.assertEqual('37=9E14' in self.words(sim), changed)
        self.assertEqual(sim.patch_list()[0]['old'], 41)
        sim.do({'do': 'poke', 'undo': 'all'})
        self.assertEqual((sim.patch_list(), sim.memory(byte, 1)), ([], [41]))

    def test_step_rewind_and_breakpoint(self):
        sim = self.on()
        before = sim.executed
        sim.do({'do': 'step'})
        self.assertEqual(sim.executed, before + 1)
        sim.do({'do': 'step', 'until': 'access'})
        self.assertGreater(sim.executed, before + 1)
        goal = sim.now - 2
        sim.do({'do': 'rewind', 'seconds': 2})
        sim.advance(100)
        self.assertTrue(sim.paused)
        self.assertAlmostEqual(sim.now, goal, delta=0.03)
        sim.do({'do': 'breakpoint', 'address': f"{sim.image_info['addresses']['main_loop']:X}"})
        sim.do({'do': 'pause', 'on': False})
        sim.advance(1)
        self.assertEqual((sim.pause_reason, sim.board.pc), ('breakpoint', sim.breakpoint))

    def test_held_button(self):
        # The builds 308 and 309 never do it by themselves; the others do, after eleven seconds
        alone = (15, 99) if b'15EA.308' in IMAGE or b'15EA.309' in IMAGE else (10.5, 12.5)
        for silent, least, most in ((False, 3.5, 5), (True, *alone)):
            sim = self.on(chipset_silent=False)
            sim.do({'do': 'set', 'values': {'chipset_silent': silent}})
            begun = sim.now
            sim.do({'do': 'power', 'down': True})
            while sim.far('E0') and sim.now < begun + 15:
                sim.advance(0.1)
            self.assertTrue(least <= sim.now - begun < most, sim.now - begun)

    def test_broken_firmware_is_shown(self):
        sim = self.on()
        sim.do({'do': 'poke', 'address': sim.image_info['addresses']['main_loop'], 'bytes': [0x7F] * 4})
        sim.advance(1)
        self.assertIsNotNone(sim.crash)
        self.assertEqual(sim.status()['code'], 'crash')
        sim.do({'do': 'poke', 'undo': 'all'})
        sim.do({'do': 'repower'})
        sim.advance(1)
        self.assertIsNone(sim.crash)

    def test_unknown_build(self):
        """The same code under another version text: addresses are searched for, and what is missing stays missing."""
        image = bytearray(IMAGE)
        at = images.VERSION.search(IMAGE).end() - 1
        image[at] ^= 1
        info = lab.Lab(STRINGS).take('x', bytes(image))['found'][0]
        self.assertFalse(info['known'])
        self.assertTrue(info['verdict'].startswith('runs'))
        sim = Sim(STRINGS, bytes(image))
        sim.advance(1)
        json.dumps(sim.state(hood=True))
        self.assertIn('3F=0800', self.words(sim))

    def test_processor_that_keeps_silent(self):
        sim = self.on(cpu_silent=True, seconds=230, battery_speed=0)
        self.assertEqual(sim.status()['code'], 'on')
        sim.advance(35)
        self.assertFalse(sim.running)               # the firmware does not run blind for ever

    @unittest.skipUnless(IMAGE and b'X415EA' in IMAGE, 'only this build reads the temperature here')
    def test_fan_is_driven_by_the_firmware(self):
        sim = self.on(cpu_temp=60, seconds=95, battery_speed=0)
        self.assertTrue(sim.fan_real)
        self.assertTrue(2600 < sim.fan < 3000, sim.fan)
        duty = sim.board.peci.duty
        sim.do({'do': 'set', 'values': {'finger_on_fan': True}})
        sim.advance(8)
        self.assertGreater(sim.board.peci.duty, duty)

    def test_bad_actions(self):
        sim = Sim(STRINGS, IMAGE)
        for action in ({}, {'do': 'set', 'values': {'x': 1}}, {'do': 'set', 'values': {'charge': 'a'}}, {'do': 'key', 'name': '?'},
                       {'do': 'poke', 'address': 0x30000, 'bytes': [1]}, {'do': 'wire', 'line': 'I2', 'cut': 'x'}):
            with self.assertRaises(BadAction):
                sim.do(action)


if __name__ == '__main__':
    unittest.main()
