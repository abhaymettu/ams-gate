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


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or immediately
        after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between. A hyphenated word
        immediately after a colon capitalizes only its first part.
      * Listed acronyms are rendered uppercase.
      * Attached punctuation is preserved.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")
    # Compose combining marks so accented letters stay inside a single word.
    x = unicodedata.normalize("NFC", x)
    if any(unicodedata.category(ch) == "Cc" and not ch.isspace() for ch in x):
        raise ValueError("input contains control characters")

    text = " ".join(x.split())
    if not text:
        raise ValueError("input must contain at least one non-whitespace character")
    if not _WORD_RE.search(text):
        raise ValueError("input must contain at least one letter or digit")

    # Collect every word as (start, end, edge, after_colon).
    #   edge:        first or last part of a hyphenated word
    #   after_colon: the word is the first word following a colon
    spans = []
    prev_end = 0
    for group in _GROUP_RE.finditer(text):
        g_start, g_end = group.span()
        # The only text between groups is whitespace and punctuation,
        # so a colon, if present, is in this gap.
        after_colon = text[prev_end:g_start].rstrip().endswith(":")
        prev_end = g_end
        cores = list(_WORD_RE.finditer(group.group()))
        last_core = len(cores) - 1
        for idx, core in enumerate(cores):
            edge = last_core > 0 and idx in (0, last_core)
            spans.append((
                g_start + core.start(),
                g_start + core.end(),
                edge,
                after_colon and idx == 0,
            ))

    last = len(spans) - 1
    pieces = []
    cursor = 0
    for i, (start, end, edge, colon) in enumerate(spans):
        word = text[start:end]
        base_lower = _APOSTROPHE_RE.split(word, maxsplit=1)[0].lower()
        capitalize = (
            i == 0
            or i == last
            or edge
            or colon
            or base_lower not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)