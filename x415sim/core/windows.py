"""What Windows learns about the laptop, and only what the firmware really tells.

The computer here is the least there can be: it switches the ACPI mode on (message CA 16 on the third message port; who
sends it on a real laptop is not established), waits for the wire SCI#, and while the "event" bit of port 66 is up it asks
for the number with command 84 and reads the page of answers again. The numbers, the bit and the page are made by the
firmware. The page is read from the memory of the controller directly; a real BIOS reaches the same bytes through ports
381, 382 and 383. The page keeps old numbers when the battery falls silent, so every number is shown with its age.
"""
import collections
import functools
import re

from ec_emulator import versions

WIRES = 0x3206                  # virtual wires to the chipset; bit 0 low = SCI#
STATUS, ANSWERS, QUESTION = 0x1500, (0x1501, 0x1502, 0x1503), 0x1504       # ports 66 and 62 from the side of the controller
READY, WAITING, COMMAND, EVENT = 1, 2, 8, 0x20
INTERRUPT, QUERY = 25, 0x84
ACPI_ON = (0xCA, 0x16)
PAGE, NUMBER = 0x80900, 0xC9
AFTER_BOOT = 8.2                # s after the reset is released; assumed
AGAIN, PATIENCE = 2.0, 1.0      # s: how often the page is read without an event, how long an answer is waited for; assumed
OLD = 4.0                       # s without a word from the battery: its numbers are old. The firmware asks it every second or two

# name: (offset in the page, bytes)
CELLS = {'plugged': (0x90, 1), 'state': (0x91, 1), 'cpu': (0x98, 1), 'fan': (0x9C, 2), 'volts': (0xA0, 2), 'left': (0xA2, 2), 'full': (0xA4, 2),
         'current': (0xAA, 2), 'design': (0xAC, 2)}
# Numbers that come from the battery -> the cell of the battery the firmware reads for them
# The firmware repeats them as they are; only the state it puts together itself, from the battery and the adapter
FROM_BATTERY = {'state': 0x16, 'volts': 0x09, 'left': 0x0F, 'current': 0x0A, 'full': 0x10, 'design': 0x18}
CONSTANT = ('full', 'design')   # read once or seldom, and there is nothing in them to grow old
SETTLED = 3.0                   # s: an answer of the battery is in the page long before that, every known build needs about one
ENDS = (0x7FFF, 0x8000)         # the current is a signed word: at an end of the scale the real one can be larger
END = re.compile(r'(ret5?|j8?|jr5?)\b')           # the code after it belongs to somebody else
HIGH, STORE = re.compile(r'sethi (\S+?),(0x[0-9a-f]+)$'), re.compile(r'(sbi|shi)\S* \S+?,\[(\S+?)\+(0x[0-9a-f]+)\]$')


@functools.lru_cache(maxsize=16)
def page_found(image):
    """Does the code of this build write all our numbers, each with its width, to the page where we read them?

    So a build nobody has seen is judged by itself and not by a list of names. The right place in the code does not prove
    the meaning of a number: that is seen later, when the page repeats what the battery has answered (see ``_judge`` in sim.py).
    """
    code = versions._code(image)
    wanted = {(PAGE + at, {1: 'sbi', 2: 'shi'}[size]) for at, size in CELLS.values()}
    for address, (size, text) in code.items():
        high = HIGH.match(text)
        if not high:
            continue
        at = address + size
        for _ in range(12):                     # the store is close to the instruction that prepares the address
            if at not in code:
                break
            store = STORE.match(code[at][1])
            if store and store.group(2) == high.group(1):
                wanted.discard((int(high.group(2), 16) + int(store.group(3), 16), store.group(1)))
            elif END.match(code[at][1]) or HIGH.match(code[at][1]) and HIGH.match(code[at][1]).group(1) == high.group(1):
                break                           # the function is over, or the register holds another address now
            at += code[at][0]
    return not wanted


def install(board):
    """One set of hooks for the whole life of a board. Without a computer the ports are plain memory, as before."""
    io, old = board.io, board.write_hooks.get(WIRES)

    def write(offset, value):
        io[offset] = value
        if board.talk:
            board.talk.hears(offset, value)

    def wires(offset, value):
        if old:
            old(offset, value)
        write(offset, value)
    board.read_hooks[STATUS] = lambda o: board.talk.status if board.talk else io[o]
    board.read_hooks[QUESTION] = lambda o: board.talk.take() if board.talk else io[o]
    board.write_hooks[WIRES] = wires
    for offset in (STATUS, *ANSWERS):
        board.write_hooks[offset] = write


class Windows:
    def __init__(self, board, log, now):
        self.board, self.log = board, log
        self.status, self.question, self.answer = board.io[STATUS] & 0xF0, 0, None
        self.asked, self.page, self.read_at, self.called = None, {}, None, False
        board.talk = self
        board.host_reports(*ACPI_ON)
        self.log.append(dict(t=now, kind='on'))

    def hears(self, offset, value):
        """The firmware has written to one of our ports."""
        if offset == WIRES:
            self.called = self.called or not value & 1
        elif offset == STATUS:
            self.status = self.status & 0x0F | value & 0xF0
        else:
            self.answer = value
            self.status |= READY

    def take(self):
        self.status &= ~WAITING
        return self.question

    def tick(self, now):
        """One step of the talk per tick of the model."""
        if self.asked is not None:
            if self.answer is not None:
                self.log.append(dict(t=now, kind='event', number=self.answer))
                self._raw(f'EC -> PC  port 62h  {self.answer:02X}   (event)')
                self.status &= ~READY
                self.asked = self.answer = None
                self._read(now)
            elif now - self.asked > PATIENCE:
                self.log.append(dict(t=now, kind='silent'))
                self.asked, self.status = None, self.status & ~(EVENT | WAITING)
        elif not self.status & EVENT:
            self.called = False
        elif self.called:
            self.question, self.asked, self.answer = QUERY, now, None
            self.status = self.status | WAITING | COMMAND
            self._raw(f'PC -> EC  port 66h  {QUERY:02X}   (what has happened?)')
            self.board.raise_interrupt(INTERRUPT)
        if self.read_at is None or now - self.read_at >= AGAIN:
            self._read(now)

    def _raw(self, text):
        if self.board.raw is not None and 'host' in self.board.raw_streams:
            self.board._raw('host', text, None)

    def _read(self, now):
        self.read_at = now
        self.page = {name: int.from_bytes(self.board.mem[PAGE + at:PAGE + at + size], 'little') for name, (at, size) in CELLS.items()}


def new_log():
    return collections.deque(maxlen=40)
