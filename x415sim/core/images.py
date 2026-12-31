"""Finding the controller firmware in what a person drops on the page. Everything happens in memory."""
import hashlib
import io
import re
import zipfile
import zlib

from ec_emulator import nds32, versions
from ec_emulator.cpu import EmulatorStop

EC_SIZE = 0x20000
NAME = re.compile(rb'ITE8\d{3}-EC-V[ -~]{0,8}')
VERSION = re.compile(rb'F\d{7}\.([A-Z0-9]{4,10})\.([0-9A-Z]{3})')
NAME_OFFSET = 0x90
MAX_FILE, MAX_TOTAL, MAX_ENTRIES = 64 << 20, 128 << 20, 200
PROGRAMMER_TAIL = 272
# The mark an ITE chip looks for: A5.., 85 12, two bytes, AA .. 55 55. Found and shown; nothing is verified
SIGNATURE = re.compile(rb'\xa5{6,8}..?\x85\x12(..)\xaa.\x55\x55', re.S)
# Hints that another maker's controller lives here. Only words found in the file, not an identification.
OTHERS = ((rb'Nuvoton|NPCX|NPCE\d{3}', 'Nuvoton'), (rb'KB9\d{3}|ENE Tech', 'ENE'), (rb'SMSC|MCHP|MEC1[0-9]{3}|MEC5[0-9]{3}', 'MEC (Microchip)'))


class NotFound(Exception):
    """args: code of the message in the strings, then values for it."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unpack(name, data, depth=0):
    """-> [(name, bytes)]. A ZIP is read in memory with limits; nothing is ever written, so paths in it mean nothing."""
    if data[:4] != b'PK\x03\x04':
        return [(name, data)]
    if depth > 1:
        return []
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        entries = [e for e in archive.infolist() if not e.is_dir()]
    except (zipfile.BadZipFile, ValueError, OSError):
        raise NotFound('bad_zip') from None
    if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_TOTAL:
        raise NotFound('big_zip')
    found = []
    for entry in sorted(entries, key=lambda e: -e.file_size):
        if entry.file_size > MAX_FILE:
            raise NotFound('big_zip')
        if entry.flag_bits & 1:
            raise NotFound('locked_zip')
        if entry.file_size < 0x8000:
            continue
        try:
            with archive.open(entry) as stream:
                body = stream.read(MAX_FILE + 1)
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, OSError, EOFError, ValueError):
            raise NotFound('bad_zip') from None
        if len(body) > MAX_FILE:
            raise NotFound('big_zip')
        found += unpack(entry.filename.replace('\\', '/').rsplit('/', 1)[-1], body, depth + 1)
    return found


def extract(name, data):
    """-> list of dict(image, where, label, version, sha256...), without copies. Raises NotFound."""
    if len(data) > MAX_FILE:
        raise NotFound('big_file')
    results, seen, half = [], set(), False
    whole = dict(name=name, size=len(data), sha256=sha256(data), zip=data[:4] == b'PK\x03\x04')
    for inner, body in unpack(name, data):
        tail = len(body) % 0x1000 == PROGRAMMER_TAIL
        for match in NAME.finditer(body):
            start = match.start() - NAME_OFFSET
            image = body[start:start + EC_SIZE] if start >= 0 else b''
            if len(image) != EC_SIZE:
                half = True
                continue
            digest = sha256(image)
            if digest in seen:
                continue
            seen.add(digest)
            version = VERSION.search(image)
            signature = SIGNATURE.search(image, 0, 0x100)
            results.append(dict(image=image, file=inner, offset=start, tail=tail, source=whole, body=len(body),
                                body_sha256=sha256(body) if whole['zip'] else whole['sha256'],
                                label_at=start + NAME_OFFSET, signature=dict(at=signature.start(), bytes=signature.group().hex(' ').upper(), sum=signature.group(1).hex(' ').upper()) if signature else None, sha256=digest,
                                label=match.group().decode('ascii').strip(), size=EC_SIZE,
                                version=version.group().decode() if version else None,
                                model=version.group(1).decode() if version else None))
    if results:
        return results
    if half:
        raise NotFound('cut')
    others = sorted({title for _, body in unpack(name, data) for pattern, title in OTHERS if re.search(pattern, body)})
    raise NotFound('other_maker' if others else 'no_ec', ', '.join(others))


def kinship(model, tested):
    """Whose firmware it is for this board, judged only by the version text inside."""
    if model == 'X415EA':
        return 'native' if tested else 'native_untested'
    if model and model.startswith('X409JA'):
        return 'older'                          # another board: Intel of the 10th generation, this one is of the 11th
    if model and model.startswith('X515EA'):
        return 'recorded' if model == 'X515EAU' and tested else 'related'
    return 'unknown'


def known(image):
    """What is known about this image before it runs."""
    digest = sha256(image)
    other = versions.OTHER_BOARDS.get(digest)
    build = None if other else versions.recognise(bytes(image)).build
    version = VERSION.search(bytes(image))
    # The version text of a build we know in an image we do not know: somebody changed it, or the file is damaged
    altered = bool(version and not (other or build) and any(
        version.group().decode().endswith('.' + known_one.ec) for known_one in versions.OTHER_BOARDS.values()))
    return dict(known=bool(other or build), altered=altered, kin=kinship(version.group(1).decode() if version else None, bool(other or build)), board=other.note if other else 'X409JA' if build else None,
                missing=[n for n, a in versions.recognise(bytes(image)).addresses.found.items() if a is None])


def probe(make_board, seconds=1.5):
    """Run it for a moment: does this image live on this core at all? -> dict(code, address, reason)."""
    board = None
    try:
        board = make_board()
        main, before = board.addresses.found['main_loop'], None
        first = nds32.decode(board.mem.__getitem__, 0).text
        if main is not None and board.run(seconds=1.0, stop_at=main):
            before = dict(executed=board.executed, time=round(board.time, 4))
        while board.time < seconds:
            board.run(seconds=0.02)
            if len(board.blocks) > 6000 or board.pc >= board.size:      # real code goes round; this one walks through data
                raise EmulatorStop('the core walks through data, this is not its code')
        words = len(board.smbus.log)
        address = board.pc
        lively = len(board.blocks) > 300
        return dict(code='runs' if lively else 'spins', first=first, main=before, address=address, executed=board.executed, words=words,
                    blocks=len(board.blocks), stray=sum(board.stray_accesses.values()))
    except nds32.UnknownInstruction as error:
        return dict(code='stopped' if board and board.executed > 20_000 else 'not_nds32', reason=str(error),
                    address=board.pc if board else 0, executed=board.executed if board else 0, words=0, blocks=0, stray=0)
    except (EmulatorStop, IndexError, ValueError, OverflowError) as error:
        return dict(code='stopped' if board and board.executed > 20_000 and len(board.blocks) < 6000 else 'not_nds32', reason=str(error) or type(error).__name__, address=board.pc if board else 0,
                    executed=board.executed if board else 0, words=0, blocks=0, stray=0)
