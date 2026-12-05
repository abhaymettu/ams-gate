import re
import unicodedata

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by single hyphens or
# apostrophes (e.g. "well-known", "don't"). Everything else (spaces, punctuation,
# underscores) is a separator and is preserved exactly as written.
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*")


def _case_word(word, capitalize):
    if word.upper() in _UPPERCASE_WORDS:
        return word.upper()
    lowered = word.lower()
    if capitalize:
        return lowered[:1].upper() + lowered[1:]
    return lowered


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    for ch in x:
        if unicodedata.category(ch) == "Cc" and not ch.isspace():
            raise ValueError(f"x contains a control character: {ch!r}")

    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")
    last = len(matches) - 1

    out = []
    pos = 0
    for k, m in enumerate(matches):
        gap = text[pos:m.start()]
        out.append(gap)
        # Forced: first or last word of the title, or immediately after a colon.
        after_colon = k > 0 and ":" in gap
        forced = k == 0 or k == last or after_colon

        pieces = m.group().split("-")
        n = len(pieces)
        cased = []
        for j, piece in enumerate(pieces):
            # Hyphenated word: first and last parts are always capitalized.
            edge = n > 1 and j in (0, n - 1)
            capitalize = edge or forced or piece.lower() not in _SMALL_WORDS
            cased.append(_case_word(piece, capitalize))
        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)