"""The processor's end of PECI, the wire on which the controller asks for its temperature.

Registers as in the related IT83xx (public in ChromiumOS EC): page 30xx, a command, two lengths and two queues.
Commands are Intel's: 01 GetTemp, A1 RdPkgConfig, A5 WrPkgConfig, F7 GetDIB. The answers follow their public description.
The temperature itself is chosen by a person.
"""
STATUS, CONTROL, COMMAND, WRITE_LENGTH, READ_LENGTH, WRITE_DATA, READ_DATA = 0x3000, 0x3001, 0x3002, 0x3004, 0x3005, 0x3006, 0x3007
BUSY, FINISHED, FAILED = 0x01, 0x02, 0x04
LIMIT = 100                     # degrees, the usual Tjmax of these processors
FAN_DUTY = 0x1807               # the firmware writes here how hard to drive the fan, 0..255
TACHOMETER = 0x181E, 0x181F     # low and high byte of the time between pulses
TACHOMETER_CLOCK = 71875        # Hz, two pulses a turn: the formula of the related IT83xx


class Peci:
    def __init__(self, board):
        self.board, self.status, self.written, self.answer = board, 0, [], []
        self.temperature, self.silent = 45, False
        self.asked = -99.0          # when the firmware last asked for the temperature
        self.commands = 0
        self.speed = 0.0            # turns a minute, set by the model of the fan
        b = board
        for i, offset in enumerate(TACHOMETER):
            b.read_hooks[offset] = lambda _, i=i: self._pulse() >> 8 * i
        b.read_hooks[STATUS] = lambda _: self.status
        b.write_hooks[STATUS] = self._clear
        b.write_hooks[CONTROL] = self._control
        b.write_hooks[WRITE_DATA] = lambda _, value: self.written.append(value)
        b.read_hooks[READ_DATA] = lambda _: self.answer.pop(0) if self.answer else 0

    def _pulse(self):
        return 0 if self.speed < 100 else min(0xFFFF, int(60 * TACHOMETER_CLOCK / (2 * self.speed)))

    def _clear(self, offset, value):
        self.status &= ~value & 0xFF

    def _control(self, offset, value):
        self.board.io[offset] = value & ~1
        if value & 1:
            self._start()
        elif value & 0x28:                      # both queues are emptied
            self.written, self.answer = [], []

    def _start(self):
        io, data = self.board.io, self.written
        self.written = []
        if self.silent or not self.board.reset_line:
            self.board.after(0.001, self._failed)       # nobody answers: the chip reports an error by itself
            return
        command, below = io[COMMAND], -(LIMIT - self.temperature) * 64 & 0xFFFF
        if not io[WRITE_LENGTH]:
            answer = []                         # a ping
        elif command == 0x01:
            answer = [below & 255, below >> 8]
            self.asked = self.board.time
        elif command == 0xF7:
            answer = [0x04, 0x31, 0, 0, 0, 0, 0, 0]
        elif command == 0xA1:
            index = data[1] if len(data) > 1 else None
            answer = [0x40] + {0x10: [0, 0, LIMIT, 0], 0x02: [below & 255, below >> 8, 0, 0]}.get(index, [0, 0, 0, 0])
        else:
            answer = [0x40]
        self.answer = answer[:io[READ_LENGTH]]
        self.commands += 1
        self.status |= BUSY

        def done():
            self.status = self.status & ~BUSY | FINISHED
        self.board.after(0.0005, done)

    def _failed(self):
        self.status |= FAILED

    @property
    def followed(self):
        """Does the firmware really read the temperature here? Not every build does."""
        return self.board.time - self.asked < 3

    @property
    def duty(self):
        return self.board.io[FAN_DUTY]
