import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

_APOSTROPHES = "'\u2019"
# One word: letters/digits, optionally joined by apostrophes (don't, NASA's).
_WORD = rf"[^\W_]+(?:[{_APOSTROPHES}][^\W_]+)*"
# One word or a hyphen-joined chain of words (state-of-the-art).
# Anything not matched (spaces, punctuation) is left exactly as written.
_TITLE_UNIT_RE = re.compile(rf"{_WORD}(?:-{_WORD})*")
_APOSTROPHE_RE = re.compile(rf"[{_APOSTROPHES}]")


def _case_part(part, capitalize):
    # Uppercase list matches the stem before any apostrophe, so "NASA's" -> "NASA's".
    stem = _APOSTROPHE_RE.split(part, maxsplit=1)[0]
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + part[len(stem):].lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def _case_unit(unit, forced):
    parts = unit.split("-")
    if len(parts) == 1:
        # Single word: small words stay lowercase unless forced
        # (first/last word of the title, or right after a colon).
        capitalize = forced or parts[0].lower() not in _SMALL_WORDS
        return _case_part(parts[0], capitalize)

    # Hyphenated: first and last parts are always capitalized;
    # inner parts follow the small-word rule.
    last = len(parts) - 1
    cased = []
    for j, part in enumerate(parts):
        capitalize = j in (0, last) or part.lower() not in _SMALL_WORDS
        cased.append(_case_part(part, capitalize))
    return "-".join(cased)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces and trim the ends.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")

    units = list(_TITLE_UNIT_RE.finditer(text))
    if not units:
        raise ValueError("x must contain at least one letter or digit")

    last = len(units) - 1
    out = []
    prev_end = 0
    for idx, m in enumerate(units):
        gap = text[prev_end:m.start()]  # punctuation/space before this word
        out.append(gap)
        after_colon = ":" in gap
        forced = idx == 0 or idx == last or after_colon
        out.append(_case_unit(m.group(), forced))
        prev_end = m.end()
    out.append(text[prev_end:])
    return "".join(out)