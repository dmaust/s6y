"""Links that carry a passage: the format s6y.io uses to open a document at
the words someone quoted, highlighted. docs/links.md is the specification and
js/passage-links.js the same thing for a browser.

A passage is three numbers: where it starts in the document's text with all
white space left out, how long it is, and a checksum of it. White space is left
out so that a link survives a change to the page's markup; the checksum is
there so that a link whose text has moved can still be found, and so that one
whose text is gone is known to be gone.

    text = "Total revenues increased 7.8% to $402.1 billion in 2025."
    passage = find(text, "revenues increased 7.8%")
    fragment = encode([passage])           # "#a=5,l,1mrvca7"
    decode(fragment)                       # [Passage(start=5, length=21, ...)]
    words(text, passage)                   # "revenues increased 7.8%"

`text` is the document's text in reading order: for an HTML page, the text of
its nodes one after another, which is what the browser module walks. Positions
and lengths count UTF-16 code units, as JavaScript does, so that the two agree
on a document with characters outside the basic plane.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import quote, unquote

# What JavaScript's \s matches: the two must leave out the same characters.
SPACE = "\t\n\x0b\x0c\r " + "".join(
    map(chr, (0xA0, 0x1680, *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF))
)
_SPACES = re.compile(f"[{re.escape(SPACE)}]+")
# Typeset quotation marks and dashes, which a quotation may have typed plainly.
# One character for one, so that positions stay the same.
_PLAIN = str.maketrans(
    {
        **dict.fromkeys(map(chr, (0x2018, 0x2019, 0x201A, 0x201B, 0x2032)), "'"),
        **dict.fromkeys(map(chr, (0x201C, 0x201D, 0x201E, 0x2033)), '"'),
        **dict.fromkeys(map(chr, (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2212)), "-"),
    }
)
PREFIX = "#a="
QUOTED = "#q="
# What a reader of links accepts: so many passages to a link, so long a passage
# (in characters without white space) and so long a note.
MOST = 50
LONGEST = 20_000
LONGEST_NOTE = 1000
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


@dataclass(frozen=True)
class Passage:
    start: int  # in the text without white space, in UTF-16 code units
    length: int
    sum: str  # the checksum of those characters
    note: str = ""  # a reader's note beside it, never part of the document


def squeeze(text: str) -> str:
    """`text` without white space: what positions count in."""
    return _SPACES.sub("", text)


def plain(text: str) -> str:
    """`text` with typeset quotation marks and dashes as a keyboard types them."""
    return text.translate(_PLAIN)


def base36(number: int) -> str:
    written = ""
    while number:
        number, digit = divmod(number, 36)
        written = _DIGITS[digit] + written
    return written or "0"


def _utf16(text: str) -> bytes:
    return text.encode("utf-16-le", "surrogatepass")


def units(text: str) -> int:
    """The length of `text` as JavaScript counts it."""
    return len(_utf16(text)) // 2


def checksum(squeezed: str) -> str:
    """The checksum of a passage's characters (white space already left out):
    each UTF-16 code unit added to 31 times the sum so far, kept to 32 bits,
    written in base 36."""
    total = 0
    data = _utf16(squeezed)
    for at in range(0, len(data), 2):
        total = (total * 31 + (data[at] | data[at + 1] << 8)) & 0xFFFFFFFF
    return base36(total)


def _cut(squeezed: str, start: int, length: int) -> str:
    """`length` code units of the squeezed text from `start`."""
    data = _utf16(squeezed)[start * 2 : (start + length) * 2]
    return data.decode("utf-16-le", "surrogatepass")


def find(text: str, quotation: str, note: str = "") -> Passage | None:
    """Where `text` has the quoted words, or None. White space does not count,
    and plain quotation marks and dashes match typeset ones; nothing else is
    forgiven, so a paraphrase or a corrected word is not found. The first
    place, if the words appear more than once (see `count`)."""
    squeezed = squeeze(text)
    wanted = plain(squeeze(quotation))
    at = plain(squeezed).find(wanted) if wanted else -1
    if at < 0 or units(wanted) > LONGEST:
        return None
    start, length = units(squeezed[:at]), units(wanted)
    return Passage(start, length, checksum(_cut(squeezed, start, length)), note[:LONGEST_NOTE])


def count(text: str, quotation: str) -> int:
    """How many times `text` has the quoted words (see `find`)."""
    wanted = plain(squeeze(quotation))
    return plain(squeeze(text)).count(wanted) if wanted else 0


def locate(text: str, passage: Passage) -> Passage | None:
    """The passage where it is in `text` now. If the text at its position still
    has its checksum, the passage itself; if the document has changed, the
    nearest stretch of that length with that checksum; None if there is none,
    which is how a link is known to quote what the document no longer says."""
    squeezed = squeeze(text)
    total, length = units(squeezed), passage.length
    if length < 1 or length > min(total, LONGEST):
        return None
    if passage.start + length <= total and (
        checksum(_cut(squeezed, passage.start, length)) == passage.sum
    ):
        return passage
    data = _utf16(squeezed)
    code = [data[at] | data[at + 1] << 8 for at in range(0, len(data), 2)]
    power = pow(31, length - 1, 1 << 32)
    rolling = 0
    for unit in code[:length]:
        rolling = (rolling * 31 + unit) & 0xFFFFFFFF
    best = None
    for at in range(total - length + 1):
        if base36(rolling) == passage.sum and (
            best is None or abs(at - passage.start) < abs(best - passage.start)
        ):
            best = at
        if at + length < total:
            rolling = (rolling - code[at] * power) & 0xFFFFFFFF
            rolling = (rolling * 31 + code[at + length]) & 0xFFFFFFFF
    return None if best is None else Passage(best, length, passage.sum, passage.note)


def words(text: str, passage: Passage) -> str | None:
    """The passage's words as `text` spaces them, or None if `text` does not
    have the passage (see `locate`)."""
    found = locate(text, passage)
    if found is None:
        return None
    taken, seen, first, last = 0, 0, None, None
    for at, character in enumerate(text):
        if character in SPACE:
            continue
        size = units(character)
        if first is None and seen >= found.start:
            first = at
        if first is not None:
            taken += size
            if taken >= found.length:
                last = at
                break
        seen += size
    return None if first is None or last is None else text[first : last + 1]


def encode(passages: Iterable[Passage]) -> str:
    """The end of an address that carries these passages: "#a=" and, for each
    in the document's order, its start, length and checksum (and its note, if
    it has one) with commas between, a semicolon between passages."""
    parts = []
    for passage in sorted(passages, key=lambda passage: passage.start):
        fields = [base36(passage.start), base36(passage.length), passage.sum]
        if passage.note:
            # As JavaScript's encodeURIComponent writes it.
            fields.append(quote(passage.note, safe="-_.!~*'()"))
        parts.append(",".join(fields))
    return PREFIX + ";".join(parts) if parts else ""


def decode(fragment: str) -> list[Passage]:
    """The passages an address's end carries (see `encode`); the address may be
    given whole. What cannot be read is left out, a mangled note dropped and
    its passage kept."""
    at = fragment.find(PREFIX)
    if at < 0:
        return []
    found = []
    for part in fragment[at + len(PREFIX) :].split(";")[:MOST]:
        fields = part.split(",")
        try:
            start, length = int(fields[0], 36), int(fields[1], 36)
        except (ValueError, IndexError):
            continue
        if start < 0 or not 0 < length <= LONGEST or len(fields) < 3 or not fields[2]:
            continue
        try:
            note = unquote(fields[3], errors="strict") if len(fields) > 3 else ""
        except UnicodeDecodeError:
            note = ""
        found.append(Passage(start, length, fields[2], note[:LONGEST_NOTE]))
    return found


def quoting(quotations: Iterable[str], notes: Iterable[str] = ()) -> str:
    """The end of an address that asks for passages by their words: "#q=" and
    the words, "&q=" for each more, "&n=" for a note to the one before. Anyone
    can write this form, by hand or by program, without the document: the page
    looks the words up and rewrites the address to the kind `encode` makes."""
    notes = list(notes)
    parts = []
    for at, quotation in enumerate(quotations):
        parts.append("q=" + quote(quotation, safe="-_.!~*'()"))
        if at < len(notes) and notes[at]:
            parts.append("n=" + quote(notes[at], safe="-_.!~*'()"))
    return "#" + "&".join(parts) if parts else ""
