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


def _base(word):
    """The part of a word before its first apostrophe (e.g. "SQL" in "SQL's")."""
    return _APOSTROPHE_RE.split(word, maxsplit=1)[0]


def _format_word(word, capitalize):
    """Case one word. Acronyms are always uppercased; otherwise capitalize or lowercase the base."""
    base = _base(word)
    suffix = word[len(base):].lower()  # e.g. "'s" in "SQL's"
    if base.upper() in _ACRONYMS:
        formatted = base.upper()
    elif capitalize:
        formatted = base[:1].upper() + base[1:].lower()
    else:
        formatted = base.lower()
    return formatted + suffix


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or immediately
        after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between.
      * Listed acronyms are rendered uppercase.
      * Attached punctuation is preserved.

    Raises:
      TypeError: if x is not a str.
      ValueError: if x contains control characters, or has no letters or digits.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")
    if any(unicodedata.category(ch) == "Cc" and not ch.isspace() for ch in x):
        raise ValueError("input contains control characters")

    # Collapse whitespace and normalize to NFC so combining marks stay attached to their letters.
    text = unicodedata.normalize("NFC", " ".join(x.split()))
    if not text:
        raise ValueError("input must contain at least one non-whitespace character")
    if not _WORD_RE.search(text):
        raise ValueError("input must contain at least one letter or digit")

    # Collect every word as (start, end, edge, after_colon).
    #   edge:        the word is the first or last part of a hyphenated group.
    #   after_colon: the word is the first word following a colon. Only the first
    #                part of a hyphenated group can be the immediate successor, so
    #                inner parts never qualify.
    words = []
    prev_end = 0
    for group in _GROUP_RE.finditer(text):
        gap = text[prev_end:group.start()]  # only non-word characters
        prev_end = group.end()
        cores = list(_WORD_RE.finditer(group.group()))
        count = len(cores)
        for idx, core in enumerate(cores):
            words.append((
                group.start() + core.start(),
                group.start() + core.end(),
                count > 1 and idx in (0, count - 1),
                idx == 0 and ":" in gap,
            ))

    last = len(words) - 1
    pieces = []
    cursor = 0
    for i, (start, end, edge, after_colon) in enumerate(words):
        word = text[start:end]
        capitalize = (
            i == 0
            or i == last
            or edge
            or after_colon
            or _base(word).lower() not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)