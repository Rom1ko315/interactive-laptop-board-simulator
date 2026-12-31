"""Bus transfers as codes and numbers. No words here: whoever shows a transfer puts them in, in the language of that moment."""

NAMES = {0x12: 'charger', 0x16: 'battery', 0x7E: 'thermistors', 0x90: 'temperature'}


def bytes_text(transfer):
    """As a logic analyser shows it: 12 3F 00 08 or 12 12 / 13 08 01."""
    w = transfer.address << 1
    if getattr(transfer, 'fault', None):
        return '—'
    if not transfer.answered:
        return f'{w | (1 if transfer.is_read and transfer.command is None else 0):02X}–'
    if transfer.protocol == 'i2c':
        first = [w] + transfer.written if transfer.written or not transfer.read else []
        read = [w | 1] + transfer.read if transfer.read else []
        return ' / '.join(' '.join(f'{b:02X}' for b in part) for part in (first, read) if part)
    if transfer.command is None:
        return f'{w | transfer.is_read:02X}'
    head = f'{w:02X} {transfer.command:02X}'
    if transfer.is_read:
        return f'{head} / {w | 1:02X} ' + ' '.join(f'{b:02X}' for b in transfer.read)
    return head + ''.join(f' {b:02X}' for b in transfer.written)


def raw_bytes(transfer):
    """START, bytes with ACK or NACK, STOP, as on the wire."""
    w = transfer.address << 1
    if getattr(transfer, 'fault', None):
        return f'no START: {transfer.fault}, wanted {w | (1 if transfer.is_read and transfer.command is None else 0):02X}'
    if not transfer.answered:
        return f'START {w | (1 if transfer.is_read and transfer.command is None else 0):02X} NACK STOP'
    raw = transfer.protocol == 'i2c'
    first = [w] + (transfer.written if raw else ([] if transfer.command is None else [transfer.command]) + ([] if transfer.is_read else transfer.written))
    text = 'START ' + ' '.join(f'{b:02X} ACK' for b in first)
    if transfer.read:
        text += f' START {w | 1:02X} ACK ' + ' '.join(f'{b:02X} ACK' for b in transfer.read[:-1])
        text = text.rstrip() + f' {transfer.read[-1]:02X} NACK'
    return text + ' STOP'


def describe(transfer):
    """-> dict(adr, who, kind R/W/N, reg, word, value). ``value``: [unit, number] or ['text', ...] or ['hex', ...], see ``meaning``."""
    wire = transfer.address << 1
    who = NAMES.get(wire)
    reg = transfer.command
    if transfer.protocol == 'i2c' and transfer.written:
        reg = transfer.written[0]
    out = dict(adr=wire, who=who or 'other', reg=reg, word=None, kind='R' if transfer.is_read or transfer.read else 'W', value=None)
    if getattr(transfer, 'fault', None):
        return dict(out, kind='N', fault=transfer.fault)
    if not transfer.answered:
        return dict(out, kind='N')
    data = transfer.read or transfer.written
    if who in ('charger', 'battery') and transfer.protocol in ('word', 'i2c') and len(data) >= 2:
        out['word'] = transfer.word if transfer.word is not None else data[0] | data[1] << 8
    out['value'] = meaning(who, reg, out['word'], data)
    return out


def meaning(who, reg, word, data):
    """What the bytes say: ['A' | 'V' | 'C' | '%', number], ['text', letters], or ['hex', digits] when nothing more is known."""
    if who == 'charger' and word is not None and reg in (0x14, 0x3F, 0x15):
        return ['V' if reg == 0x15 else 'A', word / 1000]
    if who == 'battery' and word is not None:
        if reg in (0x09, 0x15):
            return ['V', word / 1000]
        if reg in (0x0A, 0x14):
            return ['A', (word - 65536 if reg == 0x0A and word > 32767 else word) / 1000]
        if reg in (0x0D, 0x0E):
            return ['%', word]
        if reg == 0x08:
            return ['C', round(word / 10 - 273.15, 1)]
    if who == 'battery' and reg in (0x20, 0x21, 0x22, 0x23):
        return ['text', bytes(b for b in data[1:] if 32 <= b < 127).decode('ascii')]
    if who == 'temperature' and reg in (0, 1) and data:
        return ['C', data[0]]
    return ['hex', f'{word:04X}' if word is not None else ' '.join(f'{b:02X}' for b in data)]
