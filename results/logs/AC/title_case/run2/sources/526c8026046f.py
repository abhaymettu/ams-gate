import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# One word piece: letters/digits, optionally joined by apostrophes (don't, NASA's).
_PIECE = r"[^\W_]+(?:['’][^\W_]+)*"
# A word or hyphenated compound. Hyphens must sit between two non-empty pieces.
_WORD_RE = re.compile(rf"{_PIECE}(?:-{_PIECE})*")
_POSSESSIVE_RE = re.compile(r"['’]s$", re.IGNORECASE)


def _case_piece(piece, capitalize):
    # Acronyms are always uppercase, including with a possessive ending (NASA's).
    stem = _POSSESSIVE_RE.sub("", piece)
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + piece[len(stem):]
    if not capitalize:
        return piece.lower()
    # All-caps input is lowercased first; mixed-case pieces (iPhone) keep their inner capitals.
    base = piece.lower() if piece.isupper() else piece
    return base[:1].upper() + base[1:]


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    # Collapse every whitespace run (spaces, tabs, newlines) to a single space.
    text = " ".join(x.split())
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        # Text between the previous word and this one: punctuation and spacing, kept as-is.
        gap = text[pos:m.start()]
        out.append(gap)

        # Forced capitalization: first or last word, or immediately after a colon.
        forced = idx in (first, last) or ":" in gap

        pieces = m.group(0).split("-")
        if len(pieces) > 1:
            # Hyphenated: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
            ends = {0, len(pieces) - 1}
            cased = [
                _case_piece(p, j in ends or p.lower() not in _SMALL_WORDS)
                for j, p in enumerate(pieces)
            ]
        else:
            cased = [_case_piece(pieces[0], forced or pieces[0].lower() not in _SMALL_WORDS)]

        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)