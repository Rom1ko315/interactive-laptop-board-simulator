"""The page: two languages that change nothing but words, the first minute, the passport, and the layer without HTTP."""
import http.client
import json
import re
import threading
import unittest

from ec_emulator.versions import OTHER_BOARDS
from x415sim import server
from x415sim.core import first, images, passport
from x415sim.core import sim as core
from x415sim.core.actions import BadAction
from x415sim.core.api import Api
from x415sim.core.jobs import StepJobs
from x415sim.core.keyboard import LAYOUTS
from x415sim.core.scenarios import BUILDS, SCENARIOS
from x415sim.core.values import BadValues, Values

from .bench import Sim
from .test_simulator import IMAGE, ROOT, STRINGS, WORDS, needs_firmware

CYRILLIC = re.compile('[\u0400-\u04ff]')
PLACES = re.compile(r'\{[^{}]*}')


def leaves(node, path=''):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from leaves(value, f'{path}/{key}')
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from leaves(value, f'{path}/{i}')
    else:
        yield path, node


def russian(node):
    return [(path, value) for path, value in leaves(node) if isinstance(value, str) and CYRILLIC.search(value)]


class Languages(unittest.TestCase):
    FILES = ('strings', 'signals', 'board_words')

    def test_the_same_keys_and_the_same_places_for_numbers(self):
        for name in self.FILES:
            en, ru = (dict(leaves(server.read(f'{name}_{lang}.json'))) for lang in ('en', 'ru'))
            self.assertEqual(list(en), list(ru), name)
            for path in en:
                with self.subTest(name + path):
                    self.assertIs(type(en[path]), type(ru[path]))
                    if isinstance(en[path], str):
                        self.assertEqual(PLACES.findall(en[path]), PLACES.findall(ru[path]))
                        self.assertEqual(bool(en[path].strip()), bool(ru[path].strip()))
                    if not isinstance(en[path], str) or re.search(r'/(real|source)$' if name == 'signals' else r'^/facts/\d+/0$|^/stage/\d+/1$', path):          # not words
                        self.assertEqual(en[path], ru[path])

    def test_nothing_is_left_untranslated(self):
        self.assertEqual(russian(WORDS['en']), [])
        self.assertEqual(set(WORDS), set(server.LANGUAGES))

    def test_words_live_only_in_the_files_of_words(self):
        for path in (*ROOT.glob('*.py'), *(p for folder in ('x415sim', 'ec_emulator', 'tests') for p in (ROOT / folder).rglob('*'))):
            if path.suffix in ('.py', '.js', '.html', '.css') or path.suffix == '.json' and not path.stem.endswith('_ru'):
                self.assertIsNone(CYRILLIC.search(path.read_text('utf-8')), path.name)

    def test_the_page_asks_only_for_words_that_exist(self):
        for path in (ROOT / 'x415sim' / 'web').glob('*.js'):
            for root, chain in re.findall(r"(?<![\w.$'])([US])\.(\w+(?:\.\w+)*)", path.read_text('utf-8')):
                node = STRINGS['ui'] if root == 'U' else STRINGS
                for name in chain.split('.'):
                    if not isinstance(node, dict):
                        break                   # a method of a string or of a list
                    if name in ('forEach', 'map'):
                        break
                    self.assertIn(name, node, f'{path.name}: {root}.{chain}')
                    node = node[name]

    def test_the_check_of_a_measurement_does_not_depend_on_the_language(self):
        """The unit is a code: with a word of one language there the check would silently go out in the other."""
        self.assertEqual({item['unit'] for item in server.read('board_values.json')['values'].values()}, {'V', 'ms', 's', 'kohm', 'mohm', 'C'})
        for words in WORDS.values():
            board = json.loads(json.dumps(words['board']))
            board['values']['v_3VS']['measured'] = 2.4
            with self.assertRaises(BadValues) as caught:
                Values(board)
            self.assertEqual(caught.exception.args[0], 'far')

    def test_captions_that_the_core_can_choose(self):
        self.assertEqual({k for k in STRINGS['ui']['scenarios']['captions'] if '@' in k}, set(BUILDS))
        used = {step[2] for scenario in SCENARIOS.values() if scenario for step in scenario['steps']} - {None}
        self.assertLessEqual(used | {'byte_on', 'byte_before', 'byte_changed', 'byte_after'}, set(STRINGS['ui']['scenarios']['captions']))

    def test_numbers_are_written_in_the_way_of_the_language(self):
        api = Api(WORDS, StepJobs())
        texts = {lang: [r['text'] for r in json.loads(api.answer('GET', f'/api/word?reg=14&word=0E00&lang={lang}')[2])['rows']] for lang in WORDS}
        self.assertIn('3584 mA', texts['en'])
        self.assertTrue(any(re.match('3 584 ', t) for t in texts['ru']))
        refused = json.loads(api.answer('POST', '/api/do?lang=ru', b'{"do":"nonsense"}')[2])
        self.assertTrue(refused['code'] == 'action' and CYRILLIC.search(refused['error']))
        self.assertIsNone(CYRILLIC.search(json.loads(api.answer('POST', '/api/do', b'{"do":"nonsense"}')[2])['error']))

    def test_the_language_of_a_command(self):
        for arguments, lang in (([], 'en'), (['--lang', 'ru'], 'ru'), (['a.bin', '--lang=ru', '--full'], 'ru'), (['--lang', 'xx'], 'en'), (['--lang'], 'en')):
            self.assertEqual(server.wanted_language(arguments), lang)

    def test_the_page_names_its_language_when_words_come_back(self):
        page = (ROOT / 'x415sim' / 'web' / 'deep.js').read_text('utf-8')
        self.assertEqual(page.count('/api/word?'), page.count('&lang=${S.lang}'))

    @needs_firmware
    def test_one_run_in_two_languages(self):
        """The state holds codes and numbers, so it is the same to the last byte, and so is the saved file."""
        runs = {}
        for lang, words in WORDS.items():
            sim = core.Sim(words, IMAGE)
            sim.advance(2)
            for action in ({'do': 'key', 'name': 'G'}, {'do': 'move', 'name': 'volts', 'value': 7900}, {'do': 'set', 'values': {'adapter': False}},
                           {'do': 'wire', 'line': 'SDA', 'short': 'gnd'}):
                sim.do(action)
                sim.advance(1)
            runs[lang] = json.dumps(sim.state('all', hood=True), ensure_ascii=False), json.dumps(sim.repro()), sim.executed
        self.assertEqual(runs['en'], runs['ru'])
        self.assertIsNone(CYRILLIC.search(runs['en'][0]))

    @needs_firmware
    def test_a_change_of_the_language_in_the_middle_changes_nothing(self):
        def run(asks):
            api = Api(WORDS, StepJobs())
            api.lab.take('x', IMAGE)
            api.use(images.sha256(IMAGE))
            for lang in ('en', 'ru', 'en'):
                api.sim.advance(1)
                if asks:
                    for path in ('/strings.json', '/api/word?reg=12&word=0108', '/api/state', '/api/shelf', '/api/repro'):
                        code, _, body = api.answer('GET', path + ('&' if '?' in path else '?') + 'lang=' + lang)
                        self.assertEqual(code, 200)
                        if lang == 'en':
                            self.assertIsNone(CYRILLIC.search(body.decode()), path)
            return api.answer('GET', '/api/state?stream=all')[2], api.answer('GET', '/api/repro')[2]
        self.assertEqual(run(True), run(False))


class FirstMinute(unittest.TestCase):
    def test_an_honest_refusal(self):
        self.assertEqual(first.plan(b'\0' * 0x20000, None), dict(ok=False, why='no_table'))
        self.assertEqual(first.plan(b'\0' * 0x20000, 0x1FFF0)['why'], 'no_table')           # it does not fit into the image
        self.assertEqual(first.plan(bytes(range(256)) * 512, 0x17000)['why'], 'strange_table')
        self.assertEqual({'no_table', 'strange_table'}, set(STRINGS['ui']['first']['why']))
        with self.assertRaises(BadAction):
            Sim(STRINGS).do({'do': 'scenario', 'id': 'byte'})

    def test_letters_of_the_standard(self):
        self.assertEqual((len(first.SET_2), len(set(first.SET_2.values()))), (26, 26))

    @needs_firmware
    def test_a_byte_changes_and_a_key_types_another_letter(self):
        sim = Sim(STRINGS, IMAGE)
        found = sim.image_info['first']
        self.assertTrue(found['ok'])
        self.assertEqual(found['keyboard'], '15' if b'X515' in IMAGE else '14')
        self.assertEqual(found['address'], sim.image_info['addresses']['key_table'] + 16 * found['row'] + found['column'])
        sim.do({'do': 'scenario', 'id': 'byte'})
        sim.advance(4.5)
        self.assertEqual((sim.decoder.text, sim.state()['picture']), ('gq', True))
        self.assertEqual([(p['address'], p['old'], p['new']) for p in sim.patch_list()], [(found['address'], found['old'], found['letters']['Q'])])
        self.assertEqual([(k['at'], k['byte']) for k in sim.keys], [(found['address'], found['old']), (found['address'], found['letters']['Q'])])
        sim.do({'do': 'poke', 'undo': found['address']})
        sim.do({'do': 'key', 'name': 'G'})
        sim.advance(0.5)
        self.assertEqual((sim.decoder.text, sim.patch_list()), ('gqg', []))
        again = Sim(STRINGS, IMAGE)             # what a link gives to somebody else
        saved = json.loads(json.dumps(sim.repro()))
        again.do({'do': 'replay', 'options': saved['options'], 'actions': saved['actions']})
        again.advance(sim.now)
        self.assertEqual((again.executed, again.decoder.text), (sim.executed, 'gqg'))

    @needs_firmware
    def test_every_letter_that_is_offered(self):
        sim = Sim(STRINGS, IMAGE, charge=60, keyboard='15' if b'X515' in IMAGE else '14')
        sim.advance(1)
        sim.do({'do': 'power', 'seconds': 0.2})
        sim.advance(3)
        found = sim.image_info['first']
        for letter, code in found['letters'].items():
            sim.do({'do': 'type'})
            sim.do({'do': 'poke', 'address': found['address'], 'bytes': [code]})
            sim.do({'do': 'key', 'name': 'G'})
            sim.advance(0.3)
            self.assertEqual(sim.decoder.text, letter.lower())

    @needs_firmware
    def test_a_build_without_the_table(self):
        sim = Sim(STRINGS)
        image, table = bytearray(IMAGE), first.plan(IMAGE, Sim(STRINGS, IMAGE).image_info['addresses']['key_table'])['table']
        image[table:table + 128] = bytes(128)
        sim.load(bytes(image))
        self.assertFalse(sim.image_info['first']['ok'])
        with self.assertRaises(BadAction) as caught:
            sim.do({'do': 'scenario', 'id': 'byte'})
        self.assertIn(caught.exception.args[0], STRINGS['errors'])


class SpoiledKeys(unittest.TestCase):
    def test_the_page_says_which_keys_and_why(self):
        sim = Sim(STRINGS)
        self.assertEqual(sim.state()['muted'], {})
        column = {name for name, place in LAYOUTS['14'].items() if place[0] == 6}
        sim.do({'do': 'wire', 'line': 'KSO6', 'cut': 'pin'})
        self.assertEqual(sim.state()['muted'], {name: ['dead', 'KSO6'] for name in column})
        sim.do({'do': 'wire', 'line': 'KSO6', 'short': 'gnd'})
        self.assertEqual({name: x[0] for name, x in sim.state()['muted'].items()}, dict.fromkeys(column, 'joined'))
        sim.do({'do': 'wire', 'line': 'KSO6'})
        sim.do({'do': 'wire', 'line': 'KSI2', 'short': 'next'})
        spoiled = sim.state()['muted']
        self.assertEqual(set(spoiled), {name for name, place in LAYOUTS['14'].items() if place[1] in (2, 3)})
        self.assertEqual({line for _, line in spoiled.values()}, {'KSI2'})


class Layer(unittest.TestCase):
    """The same answers with HTTP around them and without it."""

    def test_the_core_needs_no_sockets_threads_clocks_or_files(self):
        for path in (ROOT / 'x415sim' / 'core').glob('*.py'):
            found = re.search(r'(?m)^\s*(import|from) (threading|socket|http|os|pathlib|time|subprocess|multiprocessing)\b|(?<!\.)\bopen\(', path.read_text('utf-8'))
            self.assertIsNone(found, path.name)

    def test_equal_answers(self):
        asked = [('GET', path, None) for path in ('/api/state', '/api/state?stream=all&hood=1&look=zz', '/strings.json', '/strings.json?lang=ru', '/api/word?reg=12&word=0108', '/api/word?reg=x',
                                                  '/api/shelf', '/api/memory?at=80&n=32', '/api/memory?at=q', '/api/find?hex=0', '/api/find?text=ITE', '/api/raw?since=-1', '/api/job', '/api/repro',
                                                  '/api/passport?sha256=0', '/nothing')]
        asked += [('POST', path, body) for path, body in (('/api/do', b'{"do":"pause","on":false}'), ('/api/do', b'{"do":"set","values":{"charge":1e309}}'), ('/api/do?lang=ru', b'[]'), ('/api/do', b'\xff'),
                                                          ('/api/use', b'{"sha256":"0"}'), ('/api/why', b'{"question":"charge"}'), ('/api/compare', b'{}'), ('/api/upload?name=a.bin', b'\0' * 5000), ('/api/nothing', b'{}'))]
        driver = server.Driver(WORDS)
        old = server.Handler.driver, server.Handler.port
        web = server.Server(('127.0.0.1', 0), server.Handler)
        server.Handler.driver, server.Handler.port = driver, web.server_address[1]
        threading.Thread(target=web.serve_forever, daemon=True).start()
        bare = Api(WORDS, StepJobs(), server.load_recordings)
        if IMAGE:
            for api in (driver.api, bare):
                api.lab.take('x', IMAGE)
                api.use(images.sha256(IMAGE))
                api.sim.advance(1)
        try:
            for method, path, body in asked:
                with self.subTest(path):
                    link = http.client.HTTPConnection('127.0.0.1', server.Handler.port, timeout=30)
                    link.request(method, path, body, {'X-Simulator': '1'} if body else {})
                    reply = link.getresponse()
                    over_http = reply.status, reply.getheader('Content-Type').split(';')[0], reply.read()
                    link.close()
                    code, kind, data = bare.answer(method, path, body or b'')
                    if path == '/api/why' and IMAGE:
                        while driver.jobs.now['running'] | bare.jobs.step():
                            pass
                        self.assertEqual(driver.jobs.now['results'], bare.jobs.now['results'])
                    self.assertEqual(over_http, (code, kind, data))
        finally:
            web.shutdown()
            web.server_close()
            server.Handler.driver, server.Handler.port = old

    def test_long_work_step_by_step(self):
        jobs = StepJobs()
        self.assertFalse(jobs.step())
        self.assertTrue(jobs.start('a', lambda: [dict(progress=0.5), dict(id=1), dict(id=2)], 'sha', 'r'))
        self.assertFalse(jobs.start('b', lambda: []))                   # one at a time
        seen = [(jobs.step(), jobs.now['progress'], len(jobs.now['results'])) for _ in range(4)]
        self.assertEqual(seen, [(True, dict(progress=0.5), 0), (True, dict(progress=0.5), 1), (True, dict(progress=0.5), 2), (False, dict(progress=0.5), 2)])
        self.assertEqual(jobs.now['stamp'], dict(sha256='sha', revision='r'))
        jobs.start('c', lambda: (1 / 0 for _ in 'x'))
        jobs.step()
        self.assertEqual((jobs.now['running'], jobs.now['error'][:17]), (False, 'ZeroDivisionError'))


class Passport(unittest.TestCase):
    def test_every_finding_has_its_words(self):
        words = STRINGS['ui']['passport']
        self.assertEqual({s for s in passport.STEPS if not s.startswith('wait_')}, set(words['items']))
        self.assertEqual(set(words['how']), {'both', 'code', 'run', 'table'})

    def test_differences(self):
        mine = [dict(id='build', value=1), dict(id='hold', value=2), dict(id='fan', value=None), dict(id='blind', value=None, skipped=True)]
        self.assertEqual(passport.differences(mine, [dict(id='build', value=9), dict(id='hold', value=3), dict(id='fan', value=None), dict(id='blind', value=5)]), ['hold'])

    @needs_firmware
    def test_the_passport_of_this_image(self):
        api = Api(WORDS, StepJobs())
        info = api.lab.take('x', IMAGE)['found'][0]
        self.assertEqual(json.loads(api.answer('POST', '/api/passport', json.dumps(dict(sha256=info['sha256'])).encode())[2]), dict(ok=True))
        while api.jobs.step():
            pass
        self.assertIsNone(api.jobs.now['error'])
        record = json.loads(api.answer('GET', '/api/passport?sha256=' + info['sha256'])[2])
        items = {item['id']: item for item in record['items']}
        self.assertEqual((record['done'], list(items)), (True, list(passport.STEPS)))
        value = {name: item['value'] for name, item in items.items()}
        version, own = info['version'].split('.', 1)[1], '15' if b'X515' in IMAGE else '14'
        self.assertEqual((value['keys']['keyboard'], value['typed']['keyboard'], value['typed']['other'].get('Fn', 0)), (own, own, None))
        self.assertLessEqual(len(value['typed']['other']), 2)
        self.assertEqual([code for code, _ in value['rating']], [0, 341, 478, 751, 887])
        self.assertEqual((items['charge']['how'], value['charge']['edge'], value['heat']['edge']), ('both', 41, 0x51))
        self.assertEqual((items['addresses']['how'], len(value['addresses'])), ('table', 8))
        self.assertTrue(all(found in (None, address) for _, address, found in value['addresses']))
        self.assertEqual('14=0900' in value['step'], version == 'X515EAU.204')
        self.assertEqual(value['hold']['seconds'], None if version[-3:] in ('308', '309') else 12)
        self.assertEqual(value['fan']['own'], version != 'X515EAU.204')
        self.assertEqual((value['polls']['period'], value['polls']['silent'][1]), (1.001, 0.005))
        self.assertEqual({name: v['limit'] for name, v in value.items() if name.startswith('wait_')}, {f'wait_{line}': None for line in passport.WAITS})
        self.assertTrue(items['blind']['skipped'])
        self.assertIsNone(CYRILLIC.search(json.dumps(record, ensure_ascii=False)))

    @needs_firmware
    def test_a_lost_press_is_not_the_end_of_patience(self):
        """With the adapter in: a press before the late supplies are ready is lost, a press after them is not, however late they were."""
        for late, press, again in ((1400, 0.8, True), (3000, 0.8, True), (3000, 4.5, False)):
            sim = Sim(STRINGS, IMAGE, charge=60)
            sim.do({'do': 'wire', 'line': 'I1', 'mode': 'late', 'value': late})
            sim.advance(press)
            sim.do({'do': 'power', 'seconds': 0.2})
            sim.advance(late / 1000 + 4)
            self.assertEqual(sim.running, not again, (late, press))
            if again:
                sim.do({'do': 'power', 'seconds': 0.2})
                sim.advance(3)
                self.assertTrue(sim.running, (late, press))

    @needs_firmware
    def test_an_unknown_build_is_not_judged_by_its_name(self):
        image = bytearray(IMAGE)
        image[images.VERSION.search(IMAGE).end() - 1] ^= 1
        api = Api(WORDS, StepJobs())
        info = api.lab.take('x', bytes(image))['found'][0]
        self.assertNotIn(info['sha256'], OTHER_BOARDS)
        self.assertEqual(passport._addresses(STRINGS, bytes(image), info)['how'], 'code')
        self.assertFalse(passport._build(STRINGS, bytes(image), info)['value']['known'])
        self.assertEqual(passport._keys(STRINGS, bytes(image), info), passport._keys(STRINGS, IMAGE, api.lab.take('y', IMAGE)['found'][0]) | dict(at=info['addresses']['key_table']))


if __name__ == '__main__':
    unittest.main()
