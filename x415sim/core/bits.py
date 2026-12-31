"""Words of the charger taken apart into fields. The table with the wording is the "bits" part of the strings.

A field: [highest bit, lowest bit, name, meaning]; the meaning is a list with one text for every value, or
{"mul": step, "add": first, "unit": text}, or {"icrit": true}. How numbers are written is the "format" part of the strings.
"""
from .power import DEFAULTS, critical


PLAIN = dict(thousands='', percent='{}%')


def decode(table, register, word, style=PLAIN):
    """-> rows of dict(bits, raw, name, text, usual); ``usual``: as after power-on. An unknown register gives []."""
    rows = []
    for high, low, name, meaning in table.get(f'{register:02X}', {}).get('fields', ()):
        size = high - low + 1
        value, first = word >> low & (1 << size) - 1, DEFAULTS.get(register, 0) >> low & (1 << size) - 1
        rows.append(dict(bits=f'{high}–{low}' if size > 1 else str(high), raw=f'{value:0{size}b}', name=name, text=_text(meaning, value, style), usual=value == first))
    return rows


def _text(meaning, value, style):
    if isinstance(meaning, list):
        return meaning[value]
    if 'icrit' in meaning:
        percent = critical(value << 11)
        return meaning['none'] if percent > 1000 else style['percent'].format(percent)
    return f"{meaning.get('add', 0) + value * meaning['mul']:,}".replace(',', style['thousands']) + ' ' + meaning['unit']
