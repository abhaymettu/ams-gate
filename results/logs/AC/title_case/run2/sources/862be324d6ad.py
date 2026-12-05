import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word part: letters/digits, optionally joined by inner apostrophes (don't, rock'n'roll).
_PART = r"[^\W_]+(?:['’][^\W_]+)*"
# A title word: one or more parts joined by hyphens (feed-forward, state-of-the-art).
_WORD_RE = re.compile(_PART + r"(?:-" + _PART + r")*")
# Acronym followed by a possessive 's, e.g. NASA's.
_POSSESSIVE_RE = re.compile(r"([^\W_]+)(['’])[sS]")
# Non-word, non-colon characters at the end of the text before a word.
_TRAILING_NOISE_RE = re.compile(r"[^\w:]+$")


def _after_colon(text, start):
    """True if the word starting at `start` immediately follows a colon,
    ignoring intervening whitespace and punctuation such as quotes or brackets."""
    return _TRAILING_NOISE_RE.sub("", text[:start]).endswith(":")


def _case_part(part, capitalize):
    m = _POSSESSIVE_RE.fullmatch(part)
    if m and m.group(1).upper() in _UPPERCASE_WORDS:
        return m.group(1).upper() + m.group(2) + "s"
    if part.upper() in _UPPERCASE_WORDS:
        return part.upper()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def _case_word(word, forced):
    parts = word.split("-")
    if len(parts) == 1:
        return _case_part(word, forced or word.lower() not in _SMALL_WORDS)
    # Hyphenated: first and last parts are always capitalized;
    # inner parts follow the small-word rule.
    last = len(parts) - 1
    return "-".join(
        _case_part(part, j in (0, last) or part.lower() not in _SMALL_WORDS)
        for j, part in enumerate(parts)
    )


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    text = " ".join(x.split())  # collapse all whitespace to single spaces
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for n, m in enumerate(matches):
        out.append(text[pos:m.start()])  # punctuation and spaces kept verbatim
        forced = n in (first, last) or _after_colon(text, m.start())
        out.append(_case_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)