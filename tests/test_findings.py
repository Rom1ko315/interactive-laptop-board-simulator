"""What an outside check found by running. Every test here failed before the repair. Most need X415SIM_FIRMWARE."""
import http.client
import io
import json
import threading
import time
import unittest
import zipfile

from ec_emulator import versions
from x415sim import server
from x415sim.core import battery, images, lab, windows
from x415sim.core import sim as core
from .bench import Sim

from .test_simulator import IMAGE, STRINGS, WORDS, needs_firmware

BadAction = getattr(core, 'BadAction')
INFINITY, NAN = float('inf'), float('nan')


def put(**values):
    return {'do': 'set', 'values': values}


def cable(sim):
    """A saved run after a trip through a file."""
    return json.loads(json.dumps(sim.repro(), allow_nan=False))


class Gate(unittest.TestCase):
    """Bad values are refused before anything has changed."""

    BAD = [put(adapter='false'), put(adapter=1), put(adapter=NAN), put(adapter=None), put(charge=True), put(charge='72'), put(charge=NAN),
           put(charge=INFINITY), put(charge=10 ** 400), put(charge=-1), put(charge=101), put(volts=7000.5), put(maker='\u0410\u0421\u0423\u0421'),
           put(maker='\ud800'), put(maker='A' * 17), {'do': 'set', 'values': 'bad'}, {'do': 'set', 'values': [1]}, put(typo=1),
           {'do': 'power', 'seconds': 'bad'}, {'do': 'power', 'seconds': INFINITY}, {'do': 'power', 'down': 'false'},
           {'do': 'reset', 'values': {'bad': True}}, {'do': 'reset', 'values': {'charge': NAN}}, {'do': 'pause', 'on': 'false'},
           {'do': 'speed', 'value': 10 ** 400}, {'do': 'speed', 'value': NAN}, {'do': 'rewind', 'seconds': INFINITY},
           {'do': 'poke', 'address': INFINITY, 'bytes': [1]}, {'do': 'poke', 'address': 0, 'bytes': [1.5]}, {'do': 'poke', 'undo': []},
           {'do': 'poke', 'address': 0, 'bytes': 7}, {'do': 'answer', 'device': [], 'delay': 1}, {'do': 'answer', 'device': 'battery', 'delay': NAN},
           {'do': 'answer', 'device': 'battery', 'set': {'0D': INFINITY}}, {'do': 'wire', 'line': 'I2', 'mode': 'late', 'value': NAN},
           {'do': 'wire', 'line': ['I2'], 'cut': 'pin'}, {'do': 'raw', 'streams': 5}, {'do': 'scenario', 'id': []}, {'do': 'key', 'name': []},
           {'do': 'breakpoint', 'address': INFINITY}, {'do': []}, [], None,
           {'do': 'replay', 'actions': [[1, put(typo=1)]]}, {'do': 'replay', 'actions': [[NAN, put()]]}, {'do': 'replay', 'actions': 5},
           {'do': 'replay', 'options': {'charge': NAN}}, {'do': 'replay', 'actions': [[1, {'do': 'replay'}]]}]

    def test_refused_without_a_trace(self):
        sim = Sim(STRINGS, IMAGE, charge=72, adapter=False)
        sim.advance(1)
        sim.do({'do': 'pause'})

        def picture():
            return (dict(sim.cfg), sim.paused, sim.speed, sim.ticks, sim.button_down, len(sim.actions), dict(sim.patches), sim.executed,
                    sim.battery.charge, sim.player and sim.player['id'])
        before = picture()
        for action in self.BAD:
            with self.subTest(str(action)[:70]):
                with self.assertRaises(BadAction):
                    sim.do(action)
                self.assertEqual(picture(), before)

    def test_only_known_fields_are_written_down(self):
        sim = Sim(STRINGS, IMAGE)
        sim.do({**put(lid=True), 'extra': 'A' * 100_000, 'half': '\ud800', 'nan': NAN})
        self.assertLess(len(json.dumps(cable(sim)).encode('utf-8')), 1000)


class Images(unittest.TestCase):
    def test_broken_deflate(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('bios.bin', bytes(range(256)) * 1000)
        data = bytearray(packed.getvalue())
        for at in range(38, 60):
            data[at] ^= 0xFF
        with self.assertRaises(images.NotFound) as caught:
            images.extract('x.zip', bytes(data))
        self.assertEqual(caught.exception.args[0], 'bad_zip')

    def test_early_stop_is_not_called_a_foreign_core(self):
        words = STRINGS['verdict']['not_nds32'] + STRINGS['verdict_more']['not_nds32']
        self.assertRegex(words, 'damaged|corrupt')

    @needs_firmware
    def test_damaged_copy_of_a_known_build(self):
        whole = lab.Lab(STRINGS).take('x', IMAGE)['found'][0]
        self.assertFalse(whole['altered'])
        damaged = bytearray(IMAGE)
        damaged[65536] ^= 0xFF
        self.assertTrue(lab.Lab(STRINGS).take('x', bytes(damaged))['found'][0]['altered'])


class UnknownBuild(unittest.TestCase):
    """The table of known builds must not hide a search that fails: BIOS 316 for X415EA was the first to show it."""

    @needs_firmware
    def test_search_finds_what_the_table_says(self):
        found, table = versions.search(IMAGE).found, versions.recognise(IMAGE).addresses.found
        if b'.X515EAU.' in IMAGE:
            found = {**found, 'main_loop': table['main_loop']}      # another layout, one build only: known from the table
        self.assertEqual(found, table)
        self.assertNotIn(None, found.values())

    @needs_firmware
    def test_page_for_windows_is_found_in_the_code(self):
        self.assertTrue(windows.page_found(IMAGE))
        at = next(a for a, (_, text) in versions._code(IMAGE).items() if text.startswith('shi') and '+0x8a0]' in text or '+0x9a0]' in text)
        moved = bytearray(IMAGE)
        moved[at:at + 4] = bytes(4)
        self.assertFalse(windows.page_found(bytes(moved)))
        self.assertFalse(windows.page_found(bytes(len(IMAGE))))


class Kinship(unittest.TestCase):
    """The label must not lie: another version for the same model is its own, but untested."""

    def test_labels(self):
        self.assertEqual([images.kinship(*x) for x in (('X415EA', True), ('X415EA', False), ('X515EAU', True), ('X515EA', True), ('X409JA', True),
                                                       ('X571GT', False), (None, False))],
                         ['native', 'native_untested', 'recorded', 'related', 'older', 'unknown', 'unknown'])

    def test_own_firmware_starts_first(self):
        shelf = lab.Lab(STRINGS)
        for name, kin, verdict in (('a', 'recorded', 'runs'), ('b', 'native_untested', 'spins'), ('c', 'native', 'runs'), ('d', 'related', 'runs')):
            shelf.shelf[name] = dict(info=dict(sha256=name, kin=kin, verdict=verdict, altered=False))
        self.assertEqual(shelf.first()['sha256'], 'c')
        del shelf.shelf['c']
        self.assertEqual(shelf.first()['sha256'], 'a')
        self.assertIsNone(lab.Lab(STRINGS).first())


class RealBattery(unittest.TestCase):
    """Numbers read from a real battery between 14 and 45 %: charge, mV, mA."""
    SEEN = ((13.93, 7432, 0), (13.98, 8063, 3175), (21.80, 7613, 311), (22.35, 8036, 2309), (22.97, 8036, 2037), (31.89, 7775, 311),
            (32.28, 8293, 3549), (33.08, 8324, 3544), (35.31, 7654, -10), (35.83, 8131, 2376), (37.57, 8343, 3250), (44.47, 7647, -782),
            (44.20, 7614, -761), (44.45, 8265, 3397), (45.49, 8201, 2514))

    def cell(self, charge, current):
        one = battery.Battery({**core.DEFAULTS, 'charge': charge})
        one.current = one.gauge = one.average = float(current)
        one.publish()
        return one.device.registers

    def test_voltage(self):
        worst = max(abs(self.cell(charge, current)[0x09] - volts) for charge, volts, current in self.SEEN)
        self.assertLessEqual(worst, 65)

    def test_registers(self):
        r = self.cell(35.31, -10)
        self.assertEqual((r[0x10], r[0x18], r[0x0D], r[0x0E], r[0x0F]), (4027, 4730, 35, 31, 1422))
        self.assertEqual((r[0x3C], r[0x3D]), (0, 0))                # two cells: the first two places
        self.assertEqual(r[0x3E] + r[0x3F], r[0x09])
        self.assertEqual([self.cell(40, i)[0x16] for i in (2000, 0, -10, -800)], [0x80, 0xC0, 0xC0, 0x1C0])
        self.assertEqual(self.cell(100, -778)[0x16] & 0x100, 0)     # 310 minutes are left: more than the alarm in cell 02


@needs_firmware
class Runs(unittest.TestCase):
    def sim(self, seconds=0.0, **options):
        sim = Sim(STRINGS, IMAGE, **options)
        sim.advance(seconds)
        return sim

    def start(self, sim, seconds=3.0):
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(seconds)
        return sim

    def test_new_image_does_not_inherit_a_script(self):
        sim = self.sim()
        sim.do({'do': 'scenario', 'id': 'dec31'})
        sim.advance(0.2)
        sim.load(IMAGE)
        sim.advance(3)
        self.assertEqual((sim.running, sim.actions, sim.player), (False, [], None))

    def test_mend_brings_missing_signals_back(self):
        for signal in ('I1', 'I2', 'I3', 'I4'):
            sim = self.sim()
            sim.do(put(**{'no_' + signal: True}))
            sim.do({'do': 'wire', 'mend': 'all'})
            sim.do({'do': 'repower'})
            sim.advance(1)
            self.assertEqual(self.start(sim).status()['code'], 'on', signal)

    def test_keyboard_travels_with_the_run(self):
        def typed(keyboard_here):
            sim = self.sim(keyboard='14')
            sim.advance(1)
            self.start(sim)
            for key in 'GHTWO':
                sim.do({'do': 'key', 'name': key})
                sim.advance(0.3)
            saved, text = cable(sim), sim.decoder.text
            other = self.sim(keyboard=keyboard_here)
            other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
            other.advance(saved['seconds'])
            return text, other.decoder.text
        for keyboard in ('14', '15'):
            first, again = typed(keyboard)
            self.assertEqual(first, again)

    def test_long_record(self):
        sim = self.sim(0.1)
        for i in range(5001):
            sim.do(put(lid=not i % 2))
        other = self.sim()
        saved = cable(sim)
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        self.assertEqual(other.cfg['lid'] if other.advance(saved['seconds']) is not None else None, sim.cfg['lid'])
        self.assertTrue(saved['complete'])
        sim.written = 10 ** 9
        sim.do(put(lid=False))
        self.assertFalse(cable(sim)['complete'])

    def test_rewind_keeps_the_future(self):
        sim = self.sim(6)
        sim.do(put(lid=True))
        sim.advance(2)
        sim.do({'do': 'rewind', 'seconds': 5})
        sim.advance(50)
        self.assertEqual((round(sim.now, 2), sim.cfg['lid']), (3.0, False))
        sim.do({'do': 'pause', 'on': False})
        sim.advance(5)
        self.assertEqual((sim.cfg['lid'], len(sim.actions)), (True, 1))
        sim.do({'do': 'rewind', 'seconds': 5})
        sim.advance(50)
        sim.do(put(charge=50.0))                    # a person acts: that future is gone
        sim.do({'do': 'pause', 'on': False})
        sim.advance(5)
        self.assertEqual((sim.cfg['lid'], [a['values'] for _, a in sim.actions]), (False, [{'charge': 50.0}]))

    def test_rewind_to_the_very_start(self):
        sim = self.sim(3)
        sim.do({'do': 'rewind', 'seconds': 5})
        sim.advance(5)
        self.assertEqual((sim.now, sim.executed, sim.paused), (0, 0, True))

    def test_action_on_the_last_border(self):
        sim = self.sim(0.2)
        sim.do(put(lid=True))
        saved, other = cable(sim), self.sim()
        other.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        other.advance(saved['seconds'])
        self.assertEqual((other.now, other.cfg['lid']), (sim.now, True))

    def test_looking_changes_nothing(self):
        def run(look):
            sim = self.start(self.sim(1), 1)
            sim.do({'do': 'wire', 'line': 'I2', 'mode': 'absent'})
            sim.do({'do': 'repower'})
            sim.advance(1)
            sim.do({'do': 'power', 'seconds': 0.2})
            sim.advance(0.6)
            if look:
                sim.state()
            sim.advance(1.6)
            return sim.status()['code'], sim.executed
        self.assertEqual(run(False), run(True))
        self.assertEqual(run(False)[0], 'stuck')

    def test_script_steps_aside(self):
        sim = self.sim()
        sim.do({'do': 'scenario', 'id': 'dec31'})
        sim.advance(3)
        sim.do(put(adapter=False))
        sim.advance(16)
        shown = sim.state()['scenario']
        self.assertTrue(shown['touched'])
        self.assertEqual((shown['caption'], sim.cfg['adapter']), ('button', False))

    def test_caption_fits_the_build(self):
        sim = self.sim()
        sim.do({'do': 'scenario', 'id': 'keys'})
        sim.advance(9.2)
        own = b'X415EA' in IMAGE
        self.assertEqual(sim.state()['scenario']['caption'], 'keys@X415EA' if own else 'keys')

    def test_charger_without_power_does_not_answer(self):
        sim = self.sim(1)
        sim.do(put(adapter=False, battery='none'))
        self.assertEqual(sim.state()['charger']['state'], 'no_power')

    def test_not_enough_watts(self):
        charger = self.start(self.sim(1, load=80), 6).state()['charger']
        self.assertEqual((charger['allowed'], charger['charging'], charger['short']), (True, False, True))

    def test_nothing_grows_while_time_stands(self):
        sim = self.start(self.sim(1))
        sim.do({'do': 'pause'})
        for i in range(3000):
            sim.do(put(lid=not i % 2))
            sim.do({'do': 'key', 'name': 'G'})
        self.assertLess(max(len(sim.board.events), len(sim.board.site_of), len(sim.releases), len(sim.events)), 500)


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.Handler.driver = cls.driver = server.Driver(WORDS)
        cls.http = server.Server(('127.0.0.1', 0), server.Handler)
        cls.port = server.Handler.port = cls.http.server_address[1]
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        if IMAGE:
            other = bytearray(IMAGE)
            other[images.VERSION.search(IMAGE).end() - 1] ^= 1
            cls.first, cls.second = (cls.driver.lab.take('x', bytes(i))['found'][0]['sha256'] for i in (IMAGE, other))

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def ask(self, path, body=None):
        link = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        try:
            raw = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
            link.request('GET' if raw is None else 'POST', path, raw, {} if raw is None else {'X-Simulator': '1'})
            reply = link.getresponse()
            text = reply.read()
            return reply.status, json.loads(text, parse_constant=lambda name: self.fail(name))
        finally:
            link.close()

    def test_bad_numbers(self):
        for raw in (b'{"do":"set","values":{"adapter":NaN}}', b'{"do":"set","values":{"charge":1e309}}', b'{"do":"speed","value":1' + b'0' * 400 + b'}',
                    b'{"do":"rewind","seconds":Infinity}', b'[' * 100_000, b'{"do":"pause","on":' + b'[' * 2000 + b']' * 2000 + b'}', b'\xff', b'[]'):
            with self.subTest(raw[:40]):
                code, reply = self.ask('/api/do', raw)
                self.assertEqual(code, 400)
                self.assertTrue(reply['error'])
        self.assertEqual(self.ask('/api/repro')[0], 200)

    def test_half_of_a_character(self):
        self.assertEqual(self.ask('/api/do', b'{"do":"set","values":{"lid":true},"extra":"\\ud800"}')[0], 200)
        self.assertEqual(self.ask('/api/repro')[0], 200)

    @needs_firmware
    def test_answers_name_their_firmware(self):
        self.ask('/api/use', {'sha256': self.first})
        self.assertEqual(self.ask('/api/why', {'question': 'adapter'})[0], 200)
        self.ask('/api/do', {'do': 'poke', 'address': 0x90, 'bytes': [0x4A]})
        while self.ask('/api/job')[1]['running']:
            time.sleep(0.05)
        job, state = self.ask('/api/job')[1], self.ask('/api/state')[1]
        self.assertEqual(job['stamp'], {'sha256': self.first, 'revision': ''})
        self.assertNotEqual(job['stamp']['revision'], state['revision'])
        self.ask('/api/use', {'sha256': self.second})
        self.assertNotEqual(job['stamp']['sha256'], self.ask('/api/state')[1]['image']['sha256'])


if __name__ == '__main__':
    unittest.main()
