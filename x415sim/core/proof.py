"""Was it really because of my change? The same run twice: with the change and without it.

The simulator repeats itself exactly, so whatever differs between the two runs comes from the change and nothing else.
One action may set several values. Then only the value in question is left out; the others change in both runs.
"""
from difflib import SequenceMatcher

from .evidence import Watch
from .links import LOCKS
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


def left_out(action, name):
    """The same action without this value and its lock. -> action or None if nothing else was in it."""
    if action['do'] != 'set':
        return None                             # a move and a lock are about one value
    lock = LOCKS.get(name, name)
    row = {name, *(value for value, its in LOCKS.items() if its == name)}
    rest = {k: v for k, v in action['values'].items() if k not in row}
    if not any(LOCKS.get(k) == lock for k in rest):
        rest.pop(lock, None)                    # two cells have one lock: it stays while the other cell needs it
    return dict(action, values=rest) if rest else None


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
    others = [[tick, rest] for tick, rest in ((tick, left_out(action, name)) for tick, action in actions[begin:end]) if rest]
    without = _run(strings, image, saved['options'], actions[:begin] + others, first, last)
    more, less = _apart(with_it['words'], without['words'])
    pins_more, pins_less = _apart(with_it['pins'], without['pins'])
    duty, status = [without['duty'], with_it['duty']], [without['status'], with_it['status']]
    return dict(name=name, found=True, more=more, less=less, pins_more=pins_more, pins_less=pins_less, duty=duty, status=status,
                same=with_it == without)
