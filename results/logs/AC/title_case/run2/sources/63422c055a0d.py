import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is letters/digits, optionally with internal apostrophes (don't, it's).
_WORD = r"[^\W_]+(?:['\u2019][^\W_]+)*"
# A compound word is one or more words joined by hyphens (well-known, GPU-based).
_COMPOUND_RE = re.compile(_WORD + r"(?:-" + _WORD + r")*")


def _case_piece(piece, capitalize):
    if piece.upper() in _UPPERCASE_WORDS:
        return piece.upper()
    lowered = piece.lower()
    if capitalize:
        return lowered[:1].upper() + lowered[1:]
    return lowered


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_COMPOUND_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    last_idx = len(matches) - 1
    out = []
    cursor = 0
    for n, m in enumerate(matches):
        # Punctuation and spacing between words is preserved verbatim.
        gap = text[cursor:m.start()]
        out.append(gap)

        # First word, last word, or any word immediately after a colon is "forced":
        # small words are capitalized there too.
        forced = n == 0 or n == last_idx or ":" in gap

        parts = m.group(0).split("-")
        is_compound = len(parts) > 1
        cased = []
        for j, part in enumerate(parts):
            # In a hyphenated word, the first and last parts are always capitalized.
            edge = is_compound and (j == 0 or j == len(parts) - 1)
            small = part.lower() in _SMALL_WORDS
            capitalize = edge or forced or not small
            cased.append(_case_piece(part, capitalize))
        out.append("-".join(cased))
        cursor = m.end()

    out.append(text[cursor:])
    return "".join(out)