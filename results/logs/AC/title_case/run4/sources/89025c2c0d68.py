import re
import unicodedata

_ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})
_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})

# A word is a run of letters/digits, optionally with internal apostrophes (don't, rock'n'roll).
_WORD = r"[^\W_]+(?:['\u2019][^\W_]+)*"
_WORD_RE = re.compile(_WORD)
# A hyphenated group is words joined by single hyphens with no spaces (state-of-the-art).
_GROUP_RE = re.compile(_WORD + r"(?:-" + _WORD + r")*")
_APOSTROPHE_RE = re.compile(r"['\u2019]")
# Opening punctuation that may sit between a colon and the word it introduces.
_OPENERS = frozenset("\"'\u201c\u2018([{")


def _format_word(word, capitalize):
    """Case one word. Acronyms are always uppercased; otherwise capitalize or lowercase the base."""
    base = _APOSTROPHE_RE.split(word, maxsplit=1)[0]
    suffix = word[len(base):].lower()  # e.g. "'s" in "SQL's"
    if base.upper() in _ACRONYMS:
        formatted = base.upper()
    elif capitalize:
        formatted = base[:1].upper() + base[1:].lower()
    else:
        formatted = base.lower()
    return formatted + suffix


def _follows_colon(text, pos):
    """True if the nearest character before pos, skipping spaces and opening punctuation, is a colon."""
    i = pos - 1
    while i >= 0 and (text[i].isspace() or text[i] in _OPENERS):
        i -= 1
    return i >= 0 and text[i] == ":"


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or immediately
        after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between. Only the first part
        of a hyphenated word can be "immediately after a colon".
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

    # Collect every word with its span, whether it is an edge part of a
    # hyphenated word, and whether it immediately follows a colon.
    parts = []
    for group in _GROUP_RE.finditer(text):
        cores = list(_WORD_RE.finditer(group.group()))
        count = len(cores)
        group_after_colon = _follows_colon(text, group.start())
        for idx, core in enumerate(cores):
            edge = count > 1 and idx in (0, count - 1)
            after_colon = group_after_colon and idx == 0
            parts.append((
                group.start() + core.start(),
                group.start() + core.end(),
                edge,
                after_colon,
            ))

    last = len(parts) - 1
    pieces = []
    cursor = 0
    for i, (start, end, edge, after_colon) in enumerate(parts):
        word = text[start:end]
        base = _APOSTROPHE_RE.split(word, maxsplit=1)[0].lower()
        capitalize = (
            i == 0
            or i == last
            or edge
            or after_colon
            or base not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)