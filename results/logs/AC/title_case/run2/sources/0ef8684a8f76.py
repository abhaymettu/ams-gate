import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of word characters, optionally joined by hyphens or apostrophes.
_WORD_RE = re.compile(r"\w+(?:[-'\u2019]\w+)*")
# Apostrophes split a part into a base and a suffix, e.g. "NASA's" -> "NASA" + "'s".
_APOSTROPHE_RE = re.compile(r"['\u2019]")
# Opening quotes/brackets that may sit between a colon and the next word.
_OPENERS = "\"'\u201c\u2018([{ "


def _case_part(part, capitalize):
    base = _APOSTROPHE_RE.split(part, maxsplit=1)[0]
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + part[len(base):].lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")
    first, last = 0, len(matches) - 1

    out = []
    pos = 0
    for i, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between the previous word and this one
        out.append(gap)
        after_colon = gap.rstrip(_OPENERS).endswith(":")

        word = m.group()
        parts = word.split("-")
        if len(parts) == 1:
            capitalize = i in (first, last) or after_colon or word.lower() not in _SMALL_WORDS
            out.append(_case_part(word, capitalize))
        else:
            cased = []
            for j, part in enumerate(parts):
                edge = j == 0 or j == len(parts) - 1
                capitalize = edge or after_colon or part.lower() not in _SMALL_WORDS
                cased.append(_case_part(part, capitalize))
            out.append("-".join(cased))

        pos = m.end()

    out.append(text[pos:])
    return "".join(out)