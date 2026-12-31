"""The shelf of firmware images: take a file, find the controller image in it, try it, compare two of them."""
from ec_emulator import versions
from ec_emulator.x409ja import NO_KEY

from . import images
from .board import Board415
from .evidence import Watch
from .keyboard import LAYOUTS


class Lab:
    def __init__(self, strings):
        self.strings = strings
        self.shelf = {}                 # sha256 -> dict(image, info)

    def take(self, name, data):
        """A file from a person -> dict(ok, found=[...]) or dict(ok=False, code, detail)."""
        try:
            found = images.extract(name, bytes(data))
        except images.NotFound as error:
            return dict(ok=False, code=error.args[0], detail=error.args[1] if len(error.args) > 1 else '', name=name,
                        size=len(data))
        return dict(ok=True, found=[self._shelve(name, item) for item in found])

    def _shelve(self, name, item):
        digest = item['sha256']
        if digest not in self.shelf:
            image = item['image']
            info = dict(name=name, **{k: v for k, v in item.items() if k != 'image'}, **images.known(image))
            info['addresses'] = {k: v for k, v in versions.recognise(bytes(image)).addresses.found.items()}
            info['probe'] = images.probe(lambda: Board415(image, 404, True))
            info['verdict'] = self._verdict(info)
            self.shelf[digest] = dict(image=image, info=info)
        place = {k: item[k] for k in ('file', 'offset', 'tail', 'source', 'body', 'body_sha256', 'label_at')}
        self.shelf[digest]['info'].update(place, name=name)
        return dict(self.shelf[digest]['info'])

    @staticmethod
    def _verdict(info):
        code = info['probe']['code']
        if code != 'runs':
            return code
        missing = info['missing']
        if 'key_table' in missing:
            return 'runs_no_keys'
        if missing and not info['known']:
            return 'runs_partly'
        return 'runs'

    def list(self):
        return [entry['info'] for entry in self.shelf.values()]

    def first(self):
        """The image to start with: the board's own one if it is here. -> info or None."""
        ready = [info for info in self.list() if info['verdict'].startswith('runs') and not info['altered']]
        return min(ready, key=lambda info: ('native', 'native_untested').index(info['kin']) if info['kin'].startswith('native') else 2, default=None)

    def image(self, digest):
        return self.shelf[digest]['image'] if digest in self.shelf else None


STEPS = (('start', 1.0, None), ('button', 9.0, {'do': 'power', 'seconds': 0.2}),
         ('unplug', 3.0, {'do': 'set', 'values': {'adapter': False}}), ('plug', 6.0, {'do': 'set', 'values': {'adapter': True}}),
         ('to45', 3.0, {'do': 'set', 'values': {'charge': 45}}))


def run_for_compare(strings, image, keyboard='14'):
    """The same five steps and every key of one keyboard. -> dict(steps={id: words}, keys={name: printed}, crash)."""
    w = Watch(strings, image, charge=30, keyboard=keyboard)
    steps = {}
    for name, seconds, action in STEPS:
        t = w.sim.now
        if action:
            w.sim.do(action)
        w.run(seconds)
        steps[name] = [word for _, word in w.words(t)]
    keys = {}
    table = w.sim.board.addresses.found['key_table'] if w.sim.board else None
    empty = {name: table is not None and image[table + 16 * row + column] == NO_KEY for name, (column, row) in LAYOUTS[keyboard].items()}
    # Places without a key go last: after one of them the firmware takes the next key for a release
    for name in sorted(LAYOUTS[keyboard], key=empty.get):
        w.sim.do({'do': 'type'})
        w.sim.do({'do': 'key', 'name': name})
        w.sim.advance(0.24)
        sent = [n for k in w.sim.keys for n, pressed in k['names'] if pressed]
        keys[name] = sent[0] if sent else None
    return dict(steps=steps, keys=keys, crash=w.sim.crash, status=w.sim.status())


def compare(strings, first, second, keyboard='14'):
    a, b = run_for_compare(strings, first, keyboard), run_for_compare(strings, second, keyboard)
    return dict(keyboard=keyboard, crash=[a['crash'], b['crash']],
                steps=[dict(id=n, a=a['steps'][n], b=b['steps'][n], same=a['steps'][n] == b['steps'][n]) for n, *_ in STEPS],
                keys=[dict(key=k, a=a['keys'][k], b=b['keys'][k], same=a['keys'][k] == b['keys'][k]) for k in LAYOUTS[keyboard]])


REMOVABLE = ('I4', 'I1', 'H4', 'H3', 'B3', 'B5', 'I2', 'I3', 'H5', 'H6', 'E5', 'E4', 'E3', 'E1', 'E2', 'E0', 'B0', 'C6', 'SDA', 'SCL')
POWER_PINS = ('E5', 'E3', 'E4', 'E1', 'E2', 'E0')


def without_each(strings, image):
    """Start the laptop once for every line, each time without one signal. Yields rows; the first one is the whole board."""
    for line in (None, *REMOVABLE):
        w = Watch(strings, image, charge=30)
        if line in ('SDA', 'SCL'):
            w.sim.do({'do': 'wire', 'line': line, 'cut': 'pin'})
        elif line:
            w.sim.do({'do': 'wire', 'line': line, 'mode': 'absent'})
        w.run(1)
        before = len(w.words())
        w.do(4, do='power', seconds=0.2)
        sim, words = w.sim, [x for _, x in w.words()]
        orders = []
        for e in sim.events:
            if e['kind'] == 'output' and e['level'] == 1 and e['what'] in POWER_PINS and e['what'] not in orders:
                orders.append(e['what'])
        yield dict(line=line, status=sim.status(), words=len([x for x in words if x[0] == 'W']), last=words[-1] if words else None,
                   after_button=len(words) - before, charging=sim.allowed, orders=orders, light=bool(sim.board and sim.far('H7') and sim.running),
                   reset=bool(sim.board and sim.board.reset_line))
