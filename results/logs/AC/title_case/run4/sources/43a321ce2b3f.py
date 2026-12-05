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
    """Case one word.

    Listed acronyms are uppercased, including a plural 's' (GPUs, APIs).
    Otherwise the base is capitalized or lowercased. Any suffix after an
    apostrophe is lowercased, e.g. "SQL's" -> "SQL's".
    """
    base = _APOSTROPHE_RE.split(word, maxsplit=1)[0]
    suffix = word[len(base):].lower()
    upper = base.upper()
    if upper in _ACRONYMS:
        formatted = upper
    elif len(base) > 1 and base[-1] in "sS" and upper[:-1] in _ACRONYMS:
        formatted = upper[:-1] + "s"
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

    # Collect every word as (start, end, forced). "forced" means the word must be
    # capitalized regardless of the small-word list: it is an edge part of a
    # hyphenated word, or it is the first word of a group immediately after a colon.
    entries = []
    prev_end = 0
    for group in _GROUP_RE.finditer(text):
        # Only punctuation/whitespace lies between groups, so this scan is linear overall.
        gap = text[prev_end:group.start()].rstrip()
        after_colon = gap.endswith(":")
        prev_end = group.end()

        cores = list(_WORD_RE.finditer(group.group()))
        count = len(cores)
        for idx, core in enumerate(cores):
            edge = count > 1 and idx in (0, count - 1)
            forced = edge or (idx == 0 and after_colon)
            entries.append((group.start() + core.start(), group.start() + core.end(), forced))

    last = len(entries) - 1
    pieces = []
    cursor = 0
    for i, (start, end, forced) in enumerate(entries):
        word = text[start:end]
        base = _APOSTROPHE_RE.split(word, maxsplit=1)[0]
        capitalize = (
            i == 0
            or i == last
            or forced
            or base.lower() not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)