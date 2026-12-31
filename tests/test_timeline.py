"""The whole recordings: the data themselves, the way rows are paired, and pieces of the runs. The whole runs: python check.py --full"""
import copy
import unittest

from x415sim import server
from x415sim.core import evidence, timeline

from .test_simulator import IMAGE, STRINGS, WORDS, needs_firmware

RECORDINGS = server.load_recordings()
FULL = {record['id']: record for record in RECORDINGS['records']}


def cut(name, seconds):
    """The beginning of a recording with what was done until then."""
    record = copy.deepcopy(FULL[name])
    record.update(seconds=seconds, rows=[r for r in record['rows'] if r[0] < seconds])
    moments = record['scenario']['moments']
    record['scenario']['moments'] = [m for m in moments if m['near'] < seconds]
    for known in record['expect'].values():
        known['fixed']['moments'] = known['fixed']['moments'][:len(record['scenario']['moments'])]
    return record


def ask(name, seconds, way='tape', strings=STRINGS):
    strings = {**strings, 'board': evidence.as_recorded(strings['board'])}
    return timeline.judge(timeline.finish(timeline.compare(strings, IMAGE, cut(name, seconds), way)), FULL[name], IMAGE and evidence_version())


def evidence_version():
    from x415sim.core import images
    return images.VERSION.search(IMAGE).group().decode()


class Data(unittest.TestCase):
    def test_size_and_order(self):
        self.assertEqual([len(r['rows']) for r in RECORDINGS['records']], [3185, 7595, 3337])
        for record in RECORDINGS['records']:
            times = [t for t, _ in record['rows']]
            self.assertEqual(times, sorted(times))
            self.assertLess(times[-1], record['seconds'])

    def test_the_score_named_in_the_words(self):
        total = {way: [sum(r['expect'][way][k] for r in RECORDINGS['records']) for k in ('matched', 'total')] for way in timeline.WAYS}
        self.assertEqual(total, dict(tape=[14096, 14098], model=[14089, 14098]))

    def test_the_battery_has_no_name(self):
        """Its maker, chemistry, name, day and number are the invented ones and nothing else."""
        invented = {'16 20 > 0A 41 53 55 53 54 45 64 33 41 41', '16 22 > 04 4F 4F 49 30', '16 21 > 07 53 49 4D 2D 34 31 35', '16 1B > 21 50', '16 1C > 01 00'}
        for record in RECORDINGS['records']:
            self.assertLessEqual({x for _, x in record['rows'] if x[:5] in ('16 1B', '16 1C') or x[:4] == '16 2'}, invented)

    def test_every_word_of_the_answer_has_its_text(self):
        words = STRINGS['ui']['check']['full']
        self.assertEqual((set(words['names']), set(words['about']), set(words['ways'])), (set(FULL), set(FULL), set(timeline.WAYS)))
        self.assertEqual((set(words['side']), set(words['why'])), ({'sim', 'board'}, {'unknown', 'battery', 'step', 'new'}))


class Pairs(unittest.TestCase):
    ROWS = [[1.0 + n + k / 100, x] for n in range(5) for k, x in enumerate(('16 0D > 29 00', '12 3F 00 08', 'PLT_RST#=1'))]

    def match(self, sim):
        pairs, only_sim, only_board = timeline.match(sim, self.ROWS, 0.0, 0.0, 1.0, 5.5)
        return len(pairs), [sim[i][1] for i in only_sim], [self.ROWS[j][1] for j in only_board]

    def test_the_same(self):
        self.assertEqual(self.match(self.ROWS), (15, [], []))
        self.assertEqual(self.match([[t, x.replace('29 00', '2A 00')] for t, x in self.ROWS]), (15, [], []))       # the answer is not compared

    def test_a_slow_clock_is_followed_and_a_jump_is_not(self):
        self.assertEqual(self.match([[t * 1.01, x] for t, x in self.ROWS])[0], 15)
        self.assertLess(self.match([[t + 0.1 * (t > 3), x] for t, x in self.ROWS])[0], 15)

    def test_another_word_a_missing_and_a_needless_one(self):
        wrong = [list(r) for r in self.ROWS]
        wrong[4][1] = '12 3F 00 0C'
        self.assertEqual(self.match(wrong), (14, ['12 3F 00 0C'], ['12 3F 00 08']))
        self.assertEqual(self.match(self.ROWS[:4] + self.ROWS[5:]), (14, [], ['12 3F 00 08']))
        self.assertEqual(self.match(self.ROWS[:4] + [[2.005, '16 18 > 7A 12']] + self.ROWS[4:]), (15, ['16 18 > 7A 12'], []))

    def test_progress_is_not_a_result(self):
        driver = server.Driver(WORDS)
        driver.jobs.start('timeline', lambda: iter([dict(progress=0.5, id='full1', way='tape'), dict(id='full1')]))
        while driver.jobs.now['running']:
            pass
        self.assertEqual((driver.jobs.now['results'], driver.jobs.now['progress']['progress']), ([dict(id='full1')], 0.5))


@needs_firmware
class Runs(unittest.TestCase):
    def test_whole_recording_start(self):
        """The firmware starts twice, from the battery and from the adapter. One row nobody can explain yet."""
        result = ask('full1', 45.0)
        self.assertEqual([(p['row'], p['why']) for p in result['problems']], [('W 16 02=00E4', 'unknown')])
        self.assertEqual((result['total'] - result['matched'], result['fitted']), (1, 1))
        self.assertGreater(result['reactions'][1], 100)

    def test_whole_recording_step(self):
        result, foreign = ask('full3', 80.0), b'X515EAU' in IMAGE
        self.assertEqual([(p['side'], p['row'], p['why']) for p in result['problems']],
                         [] if foreign else [('board', 'R 16 18', 'step'), ('board', 'W 12 14=0900', 'step'), ('board', 'R 16 18', 'step')])
        self.assertEqual(result['verdict'] == 'other', not foreign)

    def test_whole_recording_notices_a_wrong_chipset(self):
        """The numbers the model had before: the same rows, but not in their time."""
        strings = copy.deepcopy(STRINGS)
        strings['board']['values']['t_espi']['expected'] = 20
        strings['board']['values']['t_autostart']['expected'] = 382.6
        self.assertGreater(len(ask('full1', 45.0, strings=strings)['problems']), 20)


if __name__ == '__main__':
    unittest.main()
