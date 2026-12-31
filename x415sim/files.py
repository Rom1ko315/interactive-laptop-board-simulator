"""Words, numbers of the board and recordings, read from the files of this package. The server needs them, and so does a page without a server."""
import json
import pathlib
import sys

from .core.actions import DEFAULTS
from .core.values import BadValues, Values

HERE = pathlib.Path(__file__).resolve().parent
LANGUAGES = ('en', 'ru')


def read(name):
    return json.loads((HERE / name).read_text('utf-8'))


def load_board(words, path=HERE / 'board_values.json', about=None):
    """The file a person edits by hand: a slip of the pen gets one clear line, not a traceback. ``about``: names and notes of the numbers."""
    try:
        board = json.loads(path.read_text('utf-8-sig'))
        for name, item in (about or {}).get('values', {}).items():
            if name in board['values']:
                board['values'][name].update(item)
        return board, Values(board)
    except json.JSONDecodeError as error:
        sys.exit(words['board_file'].format(path, error.lineno))
    except BadValues as error:
        code, *more = error.args
        sys.exit(words['board_' + code].format(path, *more))
    except (KeyError, TypeError, AttributeError) as error:
        sys.exit(words['board_shape'].format(path, error))


def load_strings(lang='en'):
    """All words of the page in one language, with the names of signals and registers and the numbers of the board put in."""
    strings, names, about = read(f'strings_{lang}.json'), read(f'signals_{lang}.json'), read(f'board_words_{lang}.json')
    strings['lang'], strings['names'] = lang, names
    board, values = load_board(strings['errors'], about=about)
    strings['board'] = dict(board, about=about['about'], origins=about['origins'], fingerprint=values.fingerprint)
    strings['edges'] = [round(v, 2) for v in values.adapter_edges]
    strings['defaults'] = {**DEFAULTS, **values.defaults}
    strings['bus']['registers'] = {k: {a: x['simple'] for a, x in v.items()} for k, v in names['registers'].items()}
    return strings


def load_words():
    return {lang: load_strings(lang) for lang in LANGUAGES}


def load_recordings():
    """The whole recordings of the board; the page never gets them, only the answers about them."""
    return read('core/recordings.json')
