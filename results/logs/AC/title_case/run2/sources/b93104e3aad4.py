import re
import unicodedata

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word is a run of letters/digits, optionally joined by internal hyphens or
# apostrophes (e.g. "state-of-the-art", "don't", "NASA's"). Any other character
# (spaces, punctuation, symbols) is kept as-is between words.
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")

# Opening quotes/brackets that may sit between a colon and the next word.
_OPENERS = "\"'([{\u201c\u2018\u00ab"


def _after_colon(gap):
    """True if the text between two words ends with a colon (ignoring
    whitespace and opening quotes/brackets)."""
    return gap.rstrip().rstrip(_OPENERS).rstrip().endswith(":")


def _case_part(part, capitalize):
    """Case one hyphen-free segment, which may contain an apostrophe."""
    m = re.match(r"([^'\u2019]*)(.*)", part, re.DOTALL)
    stem, rest = m.group(1), m.group(2)
    if stem.upper() in _UPPERCASE_WORDS:
        return stem.upper() + rest.lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def _case_word(word, forced):
    """Case one word. `forced` means it is first, last, or follows a colon."""
    parts = word.split("-")
    last_index = len(parts) - 1
    cased = []
    for j, part in enumerate(parts):
        if len(parts) > 1 and j in (0, last_index):
            # Hyphenated: first and last parts are always capitalized.
            capitalize = True
        else:
            # Small words stay lowercase unless forced; principal words are capitalized.
            capitalize = forced or part.lower() not in _SMALL_WORDS
        cased.append(_case_part(part, capitalize))
    return "-".join(cased)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    for ch in x:
        if unicodedata.category(ch) == "Cc" and not ch.isspace():
            raise ValueError("x must not contain control characters")

    # Collapse all whitespace runs to single spaces (and trim the ends).
    text = " ".join(x.split())
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    last_index = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]
        out.append(gap)
        forced = idx in (0, last_index) or _after_colon(gap)
        out.append(_case_word(m.group(), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)