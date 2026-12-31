"""The first minute: one byte of the real firmware is changed, and a key types another letter.

Nothing about a build is written here. The key table is where the search in the code (or the list of known builds) has found
it; a place in it holds a standard PS/2 code of set 2, the same for every PC keyboard since 1984. So the table itself says
which of the two keyboards it belongs to and what byte stands for which letter. When it does not read as a keyboard, we say so.
"""
from .keyboard import LAYOUTS

SET_2 = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', bytes.fromhex('1C 32 21 23 24 2B 34 33 43 3B 42 4B 3A 31 44 4D 15 2D 1B 2C 3C 2A 1D 22 35 1A')))
KEY, WANTED = 'G', 'Q'          # the key that is changed and the letter it gets first; a person can choose another one
ENOUGH = 16                     # of 26 letters must stand in their places: every known build keeps seven of them under private codes
BEFORE, CHANGED, AFTER = 1.6, 2.8, 3.4          # s: the key, the byte, the key again


def reads_as(image, table):
    """-> (keyboard, how many letters stand in their places) for the keyboard that fits this table best."""
    fits = {size: sum(image[table + 16 * row + column] == SET_2[letter] for letter, (column, row) in places.items() if letter in SET_2)
            for size, places in LAYOUTS.items()}
    best = max(fits, key=fits.get)
    return best, fits[best]


def plan(image, table):
    """-> dict(ok, address, key, wanted, keyboard, old, letters: letter -> byte), or dict(ok=False, why) and nothing is promised."""
    if table is None or table + 128 > len(image):
        return dict(ok=False, why='no_table')
    keyboard, fit = reads_as(image, table)
    places = LAYOUTS[keyboard]
    address = table + 16 * places[KEY][1] + places[KEY][0]
    letters = {letter: code for letter, code in SET_2.items() if image[table + 16 * places[letter][1] + places[letter][0]] == code}
    if fit < ENOUGH or KEY not in letters or WANTED not in letters:
        return dict(ok=False, why='strange_table', table=table)
    return dict(ok=True, address=address, table=table, key=KEY, wanted=WANTED, keyboard=keyboard, column=places[KEY][0], row=places[KEY][1],
                old=image[address], letters=letters)


def script(found):
    """The run for the page: the key as it was, the byte, the same key again."""
    press = {'do': 'key', 'name': found['key']}
    change = {'do': 'poke', 'address': found['address'], 'bytes': [found['letters'][found['wanted']]]}
    return dict(options=dict(charge=60, autostart=True, keyboard=found['keyboard']), length=AFTER + 0.6,
                steps=[(0.0, None, 'byte_on'), (BEFORE, press, 'byte_before'), (CHANGED, change, 'byte_changed'), (AFTER, press, 'byte_after')])
