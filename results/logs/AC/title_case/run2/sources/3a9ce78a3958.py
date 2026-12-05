import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by hyphens or apostrophes
# to more letters/digits. Everything else (spaces, attached punctuation) is kept as-is.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")


def _case_part(part, capitalize):
    # Uppercase forms apply to the base before any apostrophe, so "nasa's" -> "NASA's".
    base = re.split(r"['\u2019]", part, maxsplit=1)[0]
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + part[len(base):].lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def _case_word(word, forced):
    parts = word.split("-")
    last = len(parts) - 1
    cased = []
    for j, part in enumerate(parts):
        if len(parts) == 1:
            # Single word: capitalize if first, last, or after a colon; otherwise
            # capitalize only principal words.
            capitalize = forced or part.lower() not in _SMALL_WORDS
        else:
            # Hyphenated: first and last parts are always capitalized; inner parts
            # follow the small-word rule, with the same first/last/after-colon exception.
            capitalize = j in (0, last) or forced or part.lower() not in _SMALL_WORDS
        cased.append(_case_part(part, capitalize))
    return "-".join(cased)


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

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for k, m in enumerate(matches):
        start = m.start()
        out.append(text[pos:start])
        # "Immediately after a colon" means the previous non-space character is a colon,
        # whether or not the colon is attached to the preceding word.
        after_colon = text[:start].rstrip().endswith(":")
        forced = k in (first, last) or after_colon
        out.append(_case_word(m.group(), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)