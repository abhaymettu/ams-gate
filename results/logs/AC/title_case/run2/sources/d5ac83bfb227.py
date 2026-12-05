import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word core: letters/digits, optionally joined by hyphens or apostrophes.
# Everything between cores (punctuation, spaces, colons) is kept verbatim.
_CORE_RE = re.compile(r"[^\W_]+(?:[-'\u2019]+[^\W_]+)*")
_POSSESSIVE_RE = re.compile(r"^(.+?)['\u2019][sS]$")


def _case_piece(piece, capitalize):
    """Case one hyphen-free piece of a word."""
    m = _POSSESSIVE_RE.match(piece)
    if m and m.group(1).upper() in _UPPERCASE_WORDS:
        return m.group(1).upper() + piece[len(m.group(1)):].lower()
    if piece.upper() in _UPPERCASE_WORDS:
        return piece.upper()
    lowered = piece.lower()
    if capitalize:
        # Capitalize the first letter/digit, skipping any leading apostrophes.
        for k, ch in enumerate(lowered):
            if ch.isalnum():
                return lowered[:k] + ch.upper() + lowered[k + 1:]
    return lowered


def _case_core(core, forced):
    """Case a single word core, which may contain hyphens."""
    pieces = core.split("-")
    nonempty = [j for j, p in enumerate(pieces) if p]
    hyphenated = len(nonempty) > 1
    for j in nonempty:
        piece = pieces[j]
        if hyphenated:
            # First and last parts are always capitalized; inner parts follow the small-word rule.
            capitalize = j in (nonempty[0], nonempty[-1]) or piece.lower() not in _SMALL_WORDS
        else:
            # Small words stay lowercase unless first, last, or after a colon.
            capitalize = forced or piece.lower() not in _SMALL_WORDS
        pieces[j] = _case_piece(piece, capitalize)
    return "-".join(pieces)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse all whitespace to single spaces
    if not text:
        raise ValueError("x must contain at least one word")
    cores = list(_CORE_RE.finditer(text))
    if not cores:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last = len(cores) - 1
    for idx, m in enumerate(cores):
        gap = text[pos:m.start()]  # punctuation/colons/spaces before this word
        out.append(gap)
        forced = idx == 0 or idx == last or ":" in gap
        out.append(_case_core(m.group(), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)