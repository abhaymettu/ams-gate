import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is letters/digits, optionally joined by apostrophes (don't, rock'n'roll),
# and optionally joined into hyphenated compounds (state-of-the-art).
# Attached punctuation is never part of a word, so it is preserved as-is.
_PART = r"[^\W_]+(?:['\u2019][^\W_]+)*"
_WORD_RE = re.compile(rf"{_PART}(?:-{_PART})*")
# Characters that may sit between a colon and the following word (spaces, opening quotes/brackets).
_OPENERS = " \t\"'\u201c\u2018([{"


def _follows_colon(text, start):
    """True if the word starting at `start` immediately follows a colon."""
    head = text[:start].rstrip(_OPENERS)
    return head.endswith(":")


def _split_possessive(part):
    """Split a trailing 's or ’s so that NASA's is checked as NASA."""
    if len(part) > 2 and part[-2] in "'\u2019" and part[-1] in "sS":
        return part[:-2], part[-2] + "s"
    return part, ""


def _case_part(part, capitalize):
    base, suffix = _split_possessive(part)
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + suffix
    if not capitalize:
        return base.lower() + suffix
    head = base[:1].upper()
    # All-caps input is lowered after the first letter; mixed-case words keep their interior capitals.
    rest = base[1:].lower() if base.isupper() else base[1:]
    return head + rest + suffix


def _case_word(word, forced):
    """Case one word (possibly hyphenated). `forced` means first/last word or after a colon."""
    parts = word.split("-")
    last_index = len(parts) - 1
    out = []
    for j, part in enumerate(parts):
        if len(parts) > 1 and j in (0, last_index):
            # Hyphenated: first and last parts are always capitalized.
            capitalize = True
        else:
            base, _ = _split_possessive(part)
            capitalize = forced or base.lower() not in _SMALL_WORDS
        out.append(_case_part(part, capitalize))
    return "-".join(out)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs (including tabs/newlines) to single spaces.
    text = " ".join(x.split())
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last = len(matches) - 1
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])  # punctuation and spaces, kept as-is
        forced = idx in (0, last) or _follows_colon(text, m.start())
        out.append(_case_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)