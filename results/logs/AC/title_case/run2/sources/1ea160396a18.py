import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A letter/digit run, optionally joined by apostrophes (don't, NASA's).
_PIECE = r"[^\W_]+(?:['\u2019][^\W_]+)*"
# A word: one or more pieces joined by hyphens (state-of-the-art).
_WORD_RE = re.compile(rf"{_PIECE}(?:-{_PIECE})*")
# The leading letter/digit run of a piece.
_BASE_RE = re.compile(r"[^\W_]+")


def _case_piece(piece, capitalize):
    """Case one piece (no hyphens). Acronyms are always uppercased, even before an apostrophe suffix."""
    base = _BASE_RE.match(piece).group(0)
    rest = piece[len(base):].lower()
    if base.upper() in _UPPERCASE_WORDS:
        head = base.upper()
    elif capitalize:
        head = base[:1].upper() + base[1:].lower()
    else:
        head = base.lower()
    return head + rest


def _case_compound(token, forced):
    """Case a word that may contain hyphens.

    forced: the word is first, last, or immediately after a colon.
    A single-part word follows the small-word rule unless forced.
    In a hyphenated word, the first and last parts are always capitalized
    and inner parts follow the small-word rule.
    """
    parts = token.split("-")
    if len(parts) == 1:
        capitalize = forced or parts[0].lower() not in _SMALL_WORDS
        return _case_piece(parts[0], capitalize)

    last_index = len(parts) - 1
    cased = []
    for j, part in enumerate(parts):
        capitalize = j in (0, last_index) or part.lower() not in _SMALL_WORDS
        cased.append(_case_piece(part, capitalize))
    return "-".join(cased)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces.
    normalized = " ".join(x.split())
    matches = list(_WORD_RE.finditer(normalized))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for index, match in enumerate(matches):
        # Text between the previous word and this one: spaces, punctuation, and
        # possibly a colon. Attached punctuation is kept exactly as written.
        gap = normalized[pos:match.start()]
        out.append(gap)
        forced = index in (first, last) or ":" in gap
        out.append(_case_compound(match.group(0), forced))
        pos = match.end()
    out.append(normalized[pos:])
    return "".join(out)