"""python -m tests.full [parts] : all pairs of troubles, about an hour of one core. The work is shared by ``parts`` processes (4)."""
import itertools
import multiprocessing
import sys
import time

from .invariants import cases
from .test_invariants import run


def one(pair):
    (a, x), (b, y) = pair
    return f'{a} + {b}', run(x + y)


def main():
    parts, begun, bad = int(sys.argv[1]) if len(sys.argv) > 1 else 4, time.time(), 0
    pairs = list(itertools.combinations(sorted(cases().items()), 2))
    with multiprocessing.Pool(parts) as pool:
        for i, (name, found) in enumerate(pool.imap_unordered(one, pairs, 8), 1):
            if found:
                bad += 1
                print(name, found, flush=True)
            if i % 200 == 0:
                print(f'{i} / {len(pairs)}, {time.time() - begun:.0f} s, broken: {bad}', flush=True)
    print(f'{len(pairs)} pairs, broken: {bad}, {time.time() - begun:.0f} s')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
