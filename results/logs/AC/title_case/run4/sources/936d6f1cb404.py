import re
import unicodedata

_ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})
_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
# Apostrophe segments that stay lowercase: contraction endings ("don't", "we'll")
# and very short fragments ("rock'n'roll"). Longer segments are capitalized ("O'Neill").
_LOWERCASE_SEGMENTS = frozenset({"s", "t", "d", "m", "am", "ll", "re", "ve"})

# A word is a run of letters/digits, optionally with internal apostrophes (don't, rock'n'roll).
_WORD = r"[^\W_]+(?:['\u2019][^\W_]+)*"
_WORD_RE = re.compile(_WORD)
# A hyphenated group is words joined by single hyphens with no spaces (state-of-the-art).
_GROUP_RE = re.compile(_WORD + r"(?:-" + _WORD + r")*")
# Splits on apostrophes while keeping them in the result list.
_APOSTROPHE_SPLIT_RE = re.compile(r"(['\u2019])")


def _format_word(word, capitalize):
    """Case one word. Acronyms are always uppercased; otherwise capitalize or lowercase the base.

    Each apostrophe-separated segment after the base is capitalized only if it is
    a non-contraction segment of length two or more and the word is principal.
    """
    parts = _APOSTROPHE_SPLIT_RE.split(word)  # [base, sep, seg, sep, seg, ...]
    base = parts[0]
    if base.upper() in _ACRONYMS:
        parts[0] = base.upper()
    elif capitalize:
        parts[0] = base[:1].upper() + base[1:].lower()
    else:
        parts[0] = base.lower()

    for i in range(2, len(parts), 2):
        seg = parts[i]
        if capitalize and len(seg) >= 2 and seg.lower() not in _LOWERCASE_SEGMENTS:
            parts[i] = seg[:1].upper() + seg[1:].lower()
        else:
            parts[i] = seg.lower()
    return "".join(parts)


def _base(word):
    """Return the part of a word before its first apostrophe."""
    return _APOSTROPHE_SPLIT_RE.split(word, maxsplit=1)[0]


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or immediately
        after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between. The after-colon rule
        applies only to the first part of a hyphenated word.
      * Listed acronyms are rendered uppercase.
      * Attached punctuation is preserved.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")
    if any(unicodedata.category(ch) == "Cc" and not ch.isspace() for ch in x):
        raise ValueError("input contains control characters")

    text = " ".join(x.split())
    if not text:
        raise ValueError("input must contain at least one non-whitespace character")
    if not _WORD_RE.search(text):
        raise ValueError("input must contain at least one letter or digit")

    # Collect every word as (start, end, forced), where forced means the word is
    # a hyphen edge or directly follows a colon, so it must be capitalized.
    spans = []
    for group in _GROUP_RE.finditer(text):
        # Text is whitespace-collapsed, so at most one space precedes the group.
        j = group.start() - 1
        while j >= 0 and text[j] == " ":
            j -= 1
        after_colon = j >= 0 and text[j] == ":"

        cores = list(_WORD_RE.finditer(group.group()))
        last_core = len(cores) - 1
        for idx, core in enumerate(cores):
            edge = len(cores) > 1 and idx in (0, last_core)
            forced = edge or (idx == 0 and after_colon)
            spans.append((group.start() + core.start(), group.start() + core.end(), forced))

    last = len(spans) - 1
    pieces = []
    cursor = 0
    for i, (start, end, forced) in enumerate(spans):
        word = text[start:end]
        capitalize = (
            i == 0
            or i == last
            or forced
            or _base(word).lower() not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)