"""Long work by its name. What it needs are plain values, so it can be done in another thread, process or worker of a page.

    Task('check', strings, recordings, image=...)()  -> an iterator of pieces, see jobs.py
"""
from . import evidence, lab, passport, proof, timeline, why


def _check(strings, recordings, image):
    return evidence.everything(strings, image)


def _timeline(strings, recordings, image, version):
    return timeline.check(strings, image, version, recordings())


def _proof(strings, recordings, image, saved, name):
    yield proof.ask(strings, image, saved, name)


def _removed(strings, recordings, image):
    return lab.without_each(strings, image)


def _why(strings, recordings, image, question, patches):
    yield why.ask(strings, image, question, None, patches)


def _compare(strings, recordings, a, b, keyboard, names):
    yield dict(lab.compare(strings, a, b, keyboard), names=names)


def _passport(strings, recordings, image, info, long, native):
    """``native``: dict(image, info, items) of the native firmware to compare with; items None: not known yet; or None: there is none."""
    mine = []
    for item in passport.items(strings, image, info, long):
        if 'progress' not in item:
            mine.append(item)
        yield item
    yield dict(passport=mine)
    if native is None:
        return
    items = native['items']
    if items is None:
        items = []
        for item in passport.items(strings, native['image'], native['info']):
            if 'progress' not in item:
                items.append(item)
            else:
                yield dict(item, native=True)
        yield dict(twin=items)
    yield dict(native=dict(sha256=native['info']['sha256'], version=native['info']['version'], differs=passport.differences(mine, items)))


KINDS = dict(check=_check, timeline=_timeline, proof=_proof, removed=_removed, why=_why, compare=_compare, passport=_passport)


class Task:
    def __init__(self, kind, strings, recordings, **given):
        self.kind, self.strings, self.recordings, self.given = kind, strings, recordings, given

    def __call__(self):
        return iter(KINDS[self.kind](self.strings, self.recordings, **self.given))
