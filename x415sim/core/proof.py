"""Was it really because of my change? The same run twice: with the change and without it.

The simulator repeats itself exactly, so whatever differs between the two runs comes from the change and nothing else.
"""
from difflib import SequenceMatcher

from .evidence import Watch
from .sim import OWN, TICK, WATCHED


def last_change(actions, name):
    """The latest move of one value, a whole drag of a slider together. -> (first index, one past the last) or None."""
    def moves(item):
        return item[1]['do'] == 'set' and name in item[1]['values'] or item[1]['do'] in ('move', 'lock') and item[1]['name'] == name
    end = next((i + 1 for i in range(len(actions) - 1, -1, -1) if moves(actions[i])), None)
    if end is None:
        return None
    begin = end - 1
    while begin and moves(actions[begin - 1]) and actions[begin][0] - actions[begin - 1][0] <= 2 / TICK:
        begin -= 1
    return begin, end


def _run(strings, image, options, actions, begin, end):
    w = Watch(strings, image)
    w.sim.do({'do': 'replay', 'options': options, 'actions': actions})
    w.run(round(end * TICK - w.sim.now + WATCHED, 2))
    since = begin * TICK - 1e-6
    pins = [f"{e['what']}={e['level']}" for e in w.sim.events if e['kind'] == 'output' and e['t'] >= since and e['what'] != 'A2']
    return dict(words=[x[1:] for _, x in w.words(since) if x[0] == 'W'], pins=pins, duty=w.sim.board.peci.duty if w.sim.board else 0,
                status=w.sim.status()['code'])


def _apart(a, b):
    """What only the first list has and what only the second has, in their order."""
    more, less = [], []
    for kind, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if kind != 'equal':
            more += a[i:j]
            less += b[k:m]
    return more, less


def ask(strings, image, saved, name):
    """-> dict(name, more, less, pins_more, pins_less, duty, status, same): what the change did, or found=False."""
    actions, place = saved['actions'], last_change(saved['actions'], name)
    if name not in OWN or place is None:
        return dict(name=name, found=False)
    begin, end = place
    first, last = actions[begin][0], actions[end - 1][0]
    with_it = _run(strings, image, saved['options'], actions[:end], first, last)
    without = _run(strings, image, saved['options'], actions[:begin], first, last)
    more, less = _apart(with_it['words'], without['words'])
    pins_more, pins_less = _apart(with_it['pins'], without['pins'])
    duty, status = [without['duty'], with_it['duty']], [without['status'], with_it['status']]
    return dict(name=name, found=True, more=more, less=less, pins_more=pins_more, pins_less=pins_less, duty=duty, status=status,
                same=with_it == without)
