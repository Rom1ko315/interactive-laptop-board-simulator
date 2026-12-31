"""python -m tests.quick [FIRMWARE ...] : every test, spread over the processors, sixteen at most; without a file only what needs no firmware.

Several files are tested side by side. The longest tests go first, so nobody waits for the last one.
"""
import io
import multiprocessing
import os
import sys
import threading
import time
import unittest

ENVIRONMENT = 'X415SIM_FIRMWARE'
MODULES = ('simulator', 'findings', 'power', 'rails', 'guards', 'charger', 'windows', 'physics', 'recheck', 'timeline', 'links', 'cmos', 'heat', 'page', 'browser', 'invariants')
LONG = ('passport_of_this', 'whole_recording', 'windows_reads', 'other_builds', 'every_tick', 'keeps_silent', 'invariants', 'coincidence', 'battery_values', 'does_not_depend', 'firmware_stops', 'fan_is', 'recordings')


def pieces():
    """Names for the loader: single tests, but a whole class where it prepares something in common."""
    out = []
    for name in MODULES:
        for suite in unittest.defaultTestLoader.loadTestsFromName(f'tests.test_{name}'):
            tests = list(suite)
            if tests and 'setUpClass' in vars(type(tests[0])):
                out.append(f'{type(tests[0]).__module__}.{type(tests[0]).__qualname__}')
            else:
                out += [t.id() for t in tests]
    return sorted(set(out), key=lambda n: (next((i for i, word in enumerate(LONG) if word in n), 99), n))


def one(name):
    text = io.StringIO()
    result = unittest.TextTestRunner(text, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName(name))
    return name, result.testsRun, len(result.skipped), '' if result.wasSuccessful() else text.getvalue()


def firmware(path, pool, names, bad):
    begun, ran, skipped, failed = time.time(), 0, 0, 0
    for name, count, left, text in pool.imap_unordered(one, names):
        ran, skipped, failed = ran + count, skipped + left, failed + bool(text)
        if text:
            print(name, text, sep='\n', flush=True)
    bad.append(failed)
    print(f'{os.path.basename(path) or "no firmware"}: {ran} tests, skipped {skipped}, failed {failed}, {time.time() - begun:.0f} s', flush=True)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    paths, names, pools, bad = sys.argv[1:] or [''], pieces(), [], []
    for path in paths:
        os.environ[ENVIRONMENT] = path          # the processes of this pool read it when they start
        pools.append(multiprocessing.Pool(max(1, min(16, os.cpu_count()) // len(paths))))
    threads = [threading.Thread(target=firmware, args=(path, pool, names, bad)) for path, pool in zip(paths, pools)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for pool in pools:
        pool.terminate()
    return 1 if sum(bad) or len(bad) < len(paths) else 0


if __name__ == '__main__':
    sys.exit(main())
