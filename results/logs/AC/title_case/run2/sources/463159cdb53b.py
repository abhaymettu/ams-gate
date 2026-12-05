import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by single hyphens or
# apostrophes ("well-known", "don't"). Everything between words is kept as-is,
# which preserves attached punctuation.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
_APOSTROPHE_RE = re.compile("['\u2019]")


def _case_part(part, capitalize):
    """Case one hyphen-free piece of a word. `part` is never empty."""
    # Acronyms win over every other rule. Check the stem before any apostrophe
    # so that "NASA's" becomes "NASA's" rather than "Nasa's".
    stem = _APOSTROPHE_RE.split(part, maxsplit=1)[0]
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + part[len(stem):].lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    # Collapse every run of whitespace (spaces, tabs, newlines) to one space.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        sep = text[pos:m.start()]
        out.append(sep)
        # "Immediately after a colon": the non-space text just before this word ends in ":".
        after_colon = sep.rstrip(" ").endswith(":")
        forced = idx in (first, last) or after_colon

        word = m.group(0)
        parts = word.split("-")
        if len(parts) == 1:
            capitalize = forced or word.lower() not in _SMALL_WORDS
            out.append(_case_part(word, capitalize))
        else:
            # Hyphenated: the first and last part are always capitalized.
            # Inner parts follow the small-word rule, unless the whole word
            # is forced (first, last, or after a colon), in which case every
            # part is capitalized.
            last_part = len(parts) - 1
            cased = []
            for j, part in enumerate(parts):
                edge = j == 0 or j == last_part
                capitalize = forced or edge or part.lower() not in _SMALL_WORDS
                cased.append(_case_part(part, capitalize))
            out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)