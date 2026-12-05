import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word part is letters/digits, optionally joined by apostrophes (don't, rock'n'roll).
# A word is one or more word parts joined by hyphens (well-known, state-of-the-art).
_WORD_PART = r"[^\W_]+(?:['’][^\W_]+)*"
_WORD_RE = re.compile(rf"{_WORD_PART}(?:-{_WORD_PART})*")


def _case_part(part, capitalize):
    if part.upper() in _UPPERCASE_WORDS:
        return part.upper()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    text = " ".join(x.split())  # collapse every whitespace run to one space
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")
    first, last = 0, len(matches) - 1

    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/spaces between words, kept verbatim
        out.append(gap)
        # "Immediately after a colon": a colon sits between this word and the previous word.
        after_colon = ":" in gap
        forced = idx in (first, last) or after_colon

        parts = m.group().split("-")
        n = len(parts)
        cased = []
        for j, part in enumerate(parts):
            if n > 1 and j in (0, n - 1):
                # Hyphenated: first and last parts are always capitalized.
                capitalize = True
            else:
                # Small words stay lowercase unless the word is forced (first, last,
                # or after a colon). Applies to single words and inner hyphen parts.
                capitalize = forced or part.lower() not in _SMALL_WORDS
            cased.append(_case_part(part, capitalize))

        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])  # trailing punctuation
    return "".join(out)