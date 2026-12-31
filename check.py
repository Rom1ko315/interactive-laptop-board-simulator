"""python check.py [FILE] [--full] [--lang en|ru]: the comparison with the recordings, as a table in the terminal.

Without a key: ten short experiments and the step of 2.30 A. --full: the three whole recordings, row by row, six processes.
"""
import multiprocessing
import os
import sys
import time

from x415sim.core import evidence, lab, timeline
from x415sim.server import ENVIRONMENT, load_recordings, load_strings, wanted_language

SIGN = dict(match='✓', expected='≠', miss='✗')


def load(path, lang):
    """-> strings, what was found in the file (or None after a word about it), image."""
    strings = load_strings(lang)
    shelf = lab.Lab(strings)
    try:
        with open(path, 'rb') as file:
            taken = shelf.take(os.path.basename(path), file.read())
    except OSError as error:
        print(strings['server']['no_file'].format(path, error.strerror))
        return strings, None, None
    if not taken['ok']:
        print(strings['upload'][taken['code']].format(taken['detail']))
        return strings, None, None
    info = taken['found'][0]
    return strings, info, shelf.image(info['sha256'])


def short(strings, image):
    words, own, begun, count, near = strings['ui']['check'], strings['console'], time.time(), dict(match=0, expected=0, miss=0), []
    wide = max(len(own['board']), len(own['sim']))
    # numbers the way this language writes them
    say = lambda x: str(x).replace('.', strings['format']['decimal'])

    def show(r):
        score = own['of'].format(format(r['matched'], '>2'), format(r['total'], '<2'))
        print(f"{SIGN[r['verdict']]} {score}  {words['names'][r['id']]}  [{words['when_text'][r['when']]}]")
        for t in r['times']:
            print('            ' + own['times'].format(t['place'], say(t['board']), say(t['sim'])))
        if r['verdict'] == 'expected':
            print('            ' + words['expected'] + ': ' + ' '.join(r['sim']))
        elif not r['ok']:
            print('            ' + own['board'].ljust(wide), ' '.join(r['board']), '\n            ' + own['sim'].ljust(wide), ' '.join(r['sim']))
    for r in evidence.check(strings, image):
        count[r['verdict']] += 1
        near += [t['sim'] is not None and abs(t['sim'] - t['board']) <= 0.05 * t['board'] for t in r['times']]
        show(r)
    print('\n' + words['total'].format(count['match'], sum(count.values()), count['expected'], count['miss']))
    print(words['pauses'].format(sum(near), len(near)) + '\n')
    step = evidence.step(strings, image)
    show(step)
    print(f"\n{words['step'][step['verdict']]}\n{own['seconds'].format(round(time.time() - begun))}. {words['limits_title']}: {words['limits']}")
    return 1 if count['miss'] or step['verdict'] == 'miss' else 0


def one(work):
    """One recording in one way, in a process of its own."""
    path, number, way, lang = work
    strings, info, image = load(path, lang)
    recordings = load_recordings()
    return [r for r in timeline.check(strings, image, info['version'], dict(records=[recordings['records'][number]]), (way,)) if 'progress' not in r][0]


def row_text(row, words):
    kind, _, rest = row.partition(' ')
    place, _, what = rest.partition(' ')
    return words['rows'][kind + place].format(what) if kind + place in words['rows'] else row


def full(path, strings):
    words, begun = strings['ui']['check']['full'], time.time()
    works, total, worse, other = [(path, n, way, strings['lang']) for way in timeline.WAYS for n in range(3)], {}, 0, False
    print(words['title'] + '\n')
    with multiprocessing.Pool(min(len(works), os.cpu_count() or 1)) as pool:
        for r in pool.imap(one, works):
            if r['way'] not in total:
                total[r['way']] = [0, 0]
                print(words['ways'][r['way']] + ':')
            total[r['way']] = [total[r['way']][0] + r['matched'], total[r['way']][1] + r['total']]
            worse, other = worse + (r['verdict'] == 'worse'), other or r['verdict'] == 'other'
            print(f"  {words['names'][r['id']]}: {words['match'].format(r['matched'], r['total'])}; {words['poll'].format(*r['poll'])}; "
                  f"{words['reactions'].format(*r['reactions'])}" + (f"  ✗ {words['worse']}" if r['verdict'] == 'worse' else ''), flush=True)
            for p in r['problems']:
                print(f"      {format(p['t'], '.2f').replace('.', strings['format']['decimal'])} {words['seconds']} {words['side'][p['side']]}: {row_text(p['row'], words)}. {words['why'][p['why']]}")
    print()
    for way, score in total.items():
        print(f"{words['ways'][way]}: {words['match'].format(*score)}")
    if other:
        print(words['other'])
    print('\n' + words['fitted_title'] + ':\n' + '\n'.join('- ' + text for text in words['fitted']))
    print('\n' + strings['console']['seconds'].format(round(time.time() - begun)))
    return 1 if worse else 0


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    lang, arguments = wanted_language(sys.argv[1:]), sys.argv[1:]
    names = [a for i, a in enumerate(arguments) if not a.startswith('--') and arguments[i - 1:i] != ['--lang']]
    path = names[0] if names else os.environ.get(ENVIRONMENT, '').split(os.pathsep)[0]
    if not path:
        print(load_strings(lang)['console']['usage'].format(ENVIRONMENT))
        return 2
    strings, info, image = load(path, lang)
    if image is None:
        return 2
    print(f"{info['version'] or info['label']}: {strings['verdict'][info['verdict']]}\n")
    print(strings['ui']['check']['recorded'].format(evidence.RECORDED_WITH) + '\n')
    return full(path, strings) if '--full' in sys.argv else short(strings, image)


if __name__ == '__main__':
    sys.exit(main())
