import re
import unicodedata

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by hyphens or apostrophes.
# Underscores and all other characters act as separators and are preserved as-is.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")


def _case_word(word, capitalize):
    upper = word.upper()
    if upper in _UPPERCASE_WORDS:
        return upper
    lower = word.lower()
    if capitalize:
        return lower[:1].upper() + lower[1:]
    return lower


def solve(x):
    """Format a string as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    for ch in x:
        if unicodedata.category(ch) == "Cc" and not ch.isspace():
            raise ValueError(f"x contains a control character: {ch!r}")

    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for k, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between words; preserved verbatim
        out.append(gap)
        after_colon = ":" in gap
        forced = k in (first, last) or after_colon

        parts = m.group(0).split("-")
        last_part = len(parts) - 1
        cased = []
        for idx, part in enumerate(parts):
            hyphen_edge = len(parts) > 1 and idx in (0, last_part)
            capitalize = hyphen_edge or forced or part.lower() not in _SMALL_WORDS
            cased.append(_case_word(part, capitalize))
        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)