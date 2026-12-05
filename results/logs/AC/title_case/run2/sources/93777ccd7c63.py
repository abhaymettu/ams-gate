import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of word characters, optionally joined by internal hyphens or
# apostrophes. Everything between words (spaces, punctuation) is kept verbatim.
_WORD_RE = re.compile(r"\w+(?:['\u2019\-]\w+)*")
# Possessive suffix such as 's, used so that NASA's keeps its acronym uppercase.
_POSSESSIVE_RE = re.compile(r"^(.+?)(['\u2019][sS])$")
# Characters allowed between a colon and the next word (opening quotes/brackets).
_OPENERS = frozenset("\"'\u201c\u2018([{")


def _case_piece(piece, capitalize):
    """Case a single hyphen-free piece of a word."""
    m = _POSSESSIVE_RE.match(piece)
    base, suffix = (m.group(1), m.group(2)) if m else (piece, "")
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + suffix.lower()
    if capitalize:
        return piece[:1].upper() + piece[1:].lower()
    return piece.lower()


def _case_word(word, forced):
    """Case one word. Hyphenated words: first and last parts are always
    capitalized; inner parts follow the small-word rule."""
    parts = word.split("-")
    hyphenated = len(parts) > 1
    last = len(parts) - 1
    cased = []
    for j, part in enumerate(parts):
        is_edge = hyphenated and j in (0, last)
        is_small = part.lower() in _SMALL_WORDS
        capitalize = forced or is_edge or not is_small
        cased.append(_case_piece(part, capitalize))
    return "-".join(cased)


def _follows_colon(text, pos):
    """True if the word starting at pos is immediately after a colon."""
    k = pos - 1
    while k >= 0 and (text[k].isspace() or text[k] in _OPENERS):
        k -= 1
    return k >= 0 and text[k] == ":"


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("x must contain at least one word")
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last_index = len(matches) - 1
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])  # punctuation/spaces kept as-is
        forced = idx in (0, last_index) or _follows_colon(text, m.start())
        out.append(_case_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)