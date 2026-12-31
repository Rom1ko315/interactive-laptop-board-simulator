"""Who decided: which instruction of the firmware chose this word.

Two runs are exactly equal except for one input. While the firmware does not care, the paths through the code are the
same; the first place where they part is the decision. First the edge is found by halving, then both sides of it are
traced. Nothing about the firmware is assumed, so it also works for a build nobody has looked at, and for changed bytes.
"""
import re

from ec_emulator import nds32

from .actions import BEFORE
from .sim import Sim

BASE = dict(**BEFORE, battery_speed=0, volts_manual=True, volts=7900, computer='bios')
POWER = {'do': 'power', 'seconds': 0.2}

# id: option that is varied, its range, registers that are watched, seconds of the run, press the button or not
QUESTIONS = {
    'charge': dict(option='charge', low=1, high=99, registers=(0x37, 0x3C), seconds=4.0, press=True, start=60),
    'rating': dict(option='code', low=0, high=1023, registers=(0x3F, 0x3B), seconds=0.3, press=False, start=404),
    'heat': dict(option='thermistor_code', low=0, high=255, registers=(0x14, 0x15), seconds=4.0, press=False, start=200,
                 options=dict(thermistors=True, charge=30)),
    'adapter': dict(option='adapter', low=0, high=1, registers=(0x3D, 0x12), seconds=0.6, press=False, start=1,
                    options=dict(charge=30)),
}
FOR_REGISTER = {0x37: 'charge', 0x3C: 'charge', 0x3F: 'rating', 0x3B: 'rating', 0x14: 'heat', 0x15: 'heat', 0x12: 'heat',
                0x3D: 'adapter'}


def _run(strings, image, q, value, patches, trace=False):
    sim = Sim(strings, None)
    sim.cfg.update({**BASE, **q.get('options', {})})
    if q['option'] == 'code':
        sim.forced_code = value
    else:
        sim.cfg[q['option']] = bool(value) if q['option'] == 'adapter' else value
    sim.image, sim.journal = image, False
    sim._fresh()
    sim.patches = dict(patches)
    sim._settle('start')
    path = []
    if trace and sim.board:
        sim.board.trace = path.append
    if q['press']:
        sim.advance(1.0)                # earlier the firmware is still busy with the battery and misses the button
        sim.do(POWER)
    sim.advance(q['seconds'])
    words = tuple((e['reg'], e['word']) for e in sim.streams['charger'] if e['kind'] == 'W' and e['reg'] in q['registers'])
    return words, path, sim


def ask(strings, image, name, value=None, patches=()):
    """-> dict with the edge, the two outcomes and the instruction where the paths part."""
    q, patches = QUESTIONS[name], dict(patches)
    good = max(q['low'], min(q['high'], q['start'] if value is None else int(value)))
    outcome, runs = _run(strings, image, q, good, patches)[0], 1
    for end in (q['low'], q['high']):
        runs += 1
        if _run(strings, image, q, end, patches)[0] != outcome:
            break
    else:
        return dict(id=name, found=False, runs=runs, value=good)
    bad = end
    while abs(good - bad) > 1:
        middle = (good + bad) // 2
        runs += 1
        if _run(strings, image, q, middle, patches)[0] == outcome:
            good = middle
        else:
            bad = middle
    first, path_a, sim = _run(strings, image, q, good, patches, True)
    second, path_b, _ = _run(strings, image, q, bad, patches, True)
    result = dict(id=name, found=True, option=q['option'], good=good, bad=bad, edge=max(good, bad), runs=runs + 2,
                  words=[[f'{r:02X}={w:04X}' for r, w in side] for side in (first, second)], steps=len(path_a), parted=None)
    at = next((i for i, (a, b) in enumerate(zip(path_a, path_b)) if a != b), None)
    if at and sim.board:
        result.update(_decision(sim.board, path_a, path_b, at, max(good, bad)))
    return result


NUMBER = re.compile(r'-?0x[0-9a-f]+|-?\b\d+\b')


def _block(board, start):
    lines, pc = [], start
    for _ in range(board.blocks[start][1] if start in board.blocks else 12):
        ins = nds32.decode(board.mem.__getitem__, pc)
        lines.append((pc, ins.size, ins.text))
        pc += ins.size
        if ins.end:
            break
    return lines


def _decision(board, a, b, at, edge):
    """The branch that ended the last common block, and close to it a comparison with the edge itself, if there is one."""
    lines = _block(board, a[at - 1])
    out = dict(parted=lines[-1][0], branch=lines[-1][2], to=[a[at], b[at]], compare=None)
    near = [line for start in reversed(a[max(0, at - 4):at]) for line in reversed(_block(board, start))]
    for address, size, text in near:
        numbers = [int(n, 0) for n in NUMBER.findall(text.split(None, 1)[1])] if ' ' in text else []
        if text.startswith(('slt', 'beqc', 'bnec', 'subri', 'addi', 'subi')) and numbers and numbers[-1] in (edge, edge - 1):
            byte = next((address + i for i in range(size - 1, -1, -1) if _holds(board, address, i, size, numbers[-1])), None)
            out['compare'] = dict(address=address, text=text, number=numbers[-1], byte=byte)
            break
    return out


def _holds(board, address, offset, size, constant):
    """Is byte ``offset`` the low part of the constant? Tried on a copy: the text must follow the byte."""
    raw = [board.mem[address + i] for i in range(size)]
    if raw[offset] != constant & 255:
        return False
    before = nds32.decode(lambda a: raw[a - address], address).text
    raw[offset] ^= 1
    try:
        after = nds32.decode(lambda a: raw[a - address], address).text
    except nds32.UnknownInstruction:
        return False
    x, y = NUMBER.findall(before), NUMBER.findall(after)
    return before.split()[0] == after.split()[0] and x[:-1] == y[:-1] and int(y[-1], 0) == int(x[-1], 0) ^ 1
