import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word unit is a run of letters/digits, optionally joined by internal hyphens or
# apostrophes (straight or curly). Everything outside word units is preserved verbatim.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
_HAS_ALNUM_RE = re.compile(r"[^\W_]")
# Possessive/plural-s suffix on an acronym, e.g. NASA's.
_POSSESSIVE_RE = re.compile(r"^(.+?)(['\u2019][sS])$")


def _case_word(word, capitalize):
    upper = word.upper()
    if upper in _UPPERCASE_WORDS:
        return upper
    m = _POSSESSIVE_RE.match(word)
    if m and m.group(1).upper() in _UPPERCASE_WORDS:
        return m.group(1).upper() + m.group(2).lower()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not _HAS_ALNUM_RE.search(text):
        raise ValueError("x must contain at least one letter or digit")

    matches = list(_WORD_RE.finditer(text))
    first, last = 0, len(matches) - 1

    out = []
    pos = 0
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])  # punctuation/spaces kept as-is
        pos = m.end()

        # A word is "after a colon" if the nearest non-space character before it is ':'.
        after_colon = text[:m.start()].rstrip().endswith(":")
        forced = idx in (first, last) or after_colon

        pieces = m.group(0).split("-")
        last_piece = len(pieces) - 1
        cased = []
        for j, piece in enumerate(pieces):
            if len(pieces) > 1 and j in (0, last_piece):
                # Hyphenated: first and last parts are always capitalized.
                capitalize = True
            else:
                # Small words stay lowercase unless the word is forced
                # (first/last word of the title, or immediately after a colon).
                capitalize = forced or piece.lower() not in _SMALL_WORDS
            cased.append(_case_word(piece, capitalize))
        out.append("-".join(cased))

    out.append(text[pos:])
    return "".join(out)