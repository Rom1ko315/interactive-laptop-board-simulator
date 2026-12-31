"""Two keyboards: where each key sits in the matrix (KSO, KSI), and the decoder of what the controller sent to the PC.

Positions were obtained by pressing every place of the matrix in the emulator with the matching firmware
and reading the name of the code. Some names have two places: the arrows of the 14 inch keyboard have the codes C7..CA and
spare ones 90..93, Delete of the 15 inch one has 8D and C5. A real key is wired to one of them. The arrows C7..CA are proved
by the board itself (31 December 2026, firmware X515EAU.204: the arrow down printed Num 6); 8D for Delete is a choice, not a proof.
"""
from ec_emulator.keynames import key_name

LAYOUTS = {
    '14': {
        "Esc": (15, 1), "F1": (12, 5), "F2": (12, 1), "F3": (10, 7), "F4": (12, 0), "F5": (11, 1), "F6": (11, 4), "F7": (10, 3),
        "F8": (6, 3), "F9": (8, 0), "F10": (8, 3), "F11": (4, 0), "F12": (4, 3), "Print Screen": (10, 6), "Pause": (2, 0),
        "Insert": (5, 0), "Delete": (0, 0), "Home": (7, 0), "End": (7, 6), "Page Up": (7, 3), "Page Down": (7, 4),
        "`": (14, 3), "1": (12, 2), "2": (12, 4), "3": (10, 2), "4": (10, 4), "5": (11, 2), "6": (6, 2), "7": (8, 4), "8": (8, 2),
        "9": (4, 4), "0": (4, 2), "-": (2, 3), "=": (5, 2), "Backspace": (0, 3),
        "Tab": (14, 2), "Q": (5, 3), "W": (10, 5), "E": (11, 3), "R": (11, 5), "T": (6, 4), "Y": (6, 5), "U": (8, 5), "I": (8, 6),
        "O": (4, 5), "P": (2, 2), "[": (5, 4), "]": (0, 2), "\\": (7, 2),
        "Caps Lock": (14, 4), "A": (12, 6), "S": (6, 1), "D": (0, 6), "F": (11, 7), "G": (6, 6), "H": (8, 7), "J": (4, 7),
        "K": (5, 6), "L": (2, 4), ";": (5, 5), "'": (0, 4), "Enter": (2, 5),
        "Left Shift": (13, 2), "Z": (12, 7), "X": (12, 3), "C": (5, 1), "V": (6, 7), "B": (8, 1), "N": (4, 1), "M": (2, 6),
        ",": (2, 7), ".": (5, 7), "/": (4, 6), "Right Shift": (13, 7),
        "Left Ctrl": (1, 0), "Fn": (14, 5), "Left Win": (3, 3), "Left Alt": (9, 1), "Space": (2, 1), "Right Alt": (9, 6),
        "Menu": (14, 6), "Right Ctrl": (1, 5), "Left": (0, 5), "Up": (15, 0), "Down": (15, 7), "Right": (10, 1)},
    '15': {
        "Esc": (5, 7), "F1": (5, 3), "F2": (5, 2), "F3": (4, 6), "F4": (4, 3), "F5": (10, 4), "F6": (10, 3), "F7": (10, 2),
        "F8": (15, 1), "F9": (11, 3), "F10": (8, 4), "F11": (8, 6), "F12": (13, 3), "Print Screen": (14, 2), "Pause": (15, 3),
        "Insert": (1, 1), "Delete": (1, 0), "Home": (1, 5), "End": (14, 3), "Page Up": (1, 6), "Page Down": (4, 7),
        "`": (2, 4), "1": (2, 5), "2": (5, 5), "3": (4, 5), "4": (6, 5), "5": (6, 4), "6": (7, 4), "7": (7, 5), "8": (10, 5),
        "9": (8, 5), "0": (13, 4), "-": (13, 2), "=": (14, 4), "Backspace": (14, 5),
        "Tab": (2, 3), "Q": (2, 0), "W": (5, 6), "E": (4, 2), "R": (6, 6), "T": (6, 3), "Y": (7, 3), "U": (7, 6), "I": (10, 6),
        "O": (8, 3), "P": (13, 5), "[": (13, 6), "]": (14, 6), "\\": (8, 2),
        "Caps Lock": (4, 4), "A": (2, 7), "S": (5, 4), "D": (14, 7), "F": (6, 7), "G": (6, 2), "H": (7, 2), "J": (7, 7),
        "K": (10, 7), "L": (8, 7), ";": (13, 7), "'": (14, 0), "Enter": (14, 1),
        "Left Shift": (9, 1), "Z": (5, 1), "X": (5, 0), "C": (0, 0), "V": (6, 0), "B": (6, 1), "N": (7, 1), "M": (7, 0),
        ",": (10, 0), ".": (8, 0), "/": (13, 0), "Right Shift": (9, 0),
        "Left Ctrl": (12, 1), "Fn": (2, 2), "Left Win": (1, 3), "Left Alt": (3, 1), "Space": (4, 1), "Right Alt": (3, 0),
        "Menu": (11, 7), "Right Ctrl": (12, 0), "Left": (11, 6), "Up": (13, 1), "Down": (8, 1), "Right": (15, 2),
        "Num Lock": (1, 7), "Num /": (0, 7), "Num *": (10, 1), "Num -": (0, 1), "Num 7": (1, 4), "Num 8": (11, 2),
        "Num 9": (1, 2), "Num +": (0, 2), "Num 4": (15, 5), "Num 5": (15, 6), "Num 6": (15, 7), "Num 1": (0, 6), "Num 2": (0, 3),
        "Num 3": (0, 4), "Num Enter": (4, 0), "Num 0": (2, 1), "Num .": (0, 5)}}

SHIFTED = dict(zip("`1234567890-=[]\\;',./", '~!@#$%^&*()_+{}|:"<>?'))


class Decoder:
    """Scan code set 1 -> names of keys and typed text, as a PC with a US layout would see them."""

    def __init__(self):
        self.buffer, self.shift, self.caps, self.text = b'', False, False, ''

    def feed(self, byte):
        """-> None while a code is incomplete, otherwise (name, pressed, bytes)."""
        self.buffer += bytes([byte])
        b = self.buffer
        if b[0] == 0xE1 and len(b) < 6 or b == b'\xE0' or b in (b'\xE0\x2A', b'\xE0\xB7', b'\xE0\x2A\xE0'):
            return None
        self.buffer = b''
        code = b[1] if b[0] == 0xE0 and len(b) > 1 else b[0]
        pressed = not code & 0x80 or b[0] == 0xE1
        name = key_name(b if pressed else b'', b'' if pressed else b) or b.hex()
        if name in ('Left Shift', 'Right Shift'):
            self.shift = pressed
        elif pressed:
            self._type(name)
        return name, pressed, b

    def _type(self, name):
        if name == 'Caps Lock':
            self.caps = not self.caps
        elif name == 'Backspace':
            self.text = self.text[:-1]
        elif name in ('Enter', 'Num Enter'):
            self.text += '\n'
        elif name == 'Space':
            self.text += ' '
        elif len(name) == 1:
            if name.isalpha():
                self.text += name if self.shift != self.caps else name.lower()
            else:
                self.text += SHIFTED.get(name, name) if self.shift else name
        self.text = self.text[-400:]
