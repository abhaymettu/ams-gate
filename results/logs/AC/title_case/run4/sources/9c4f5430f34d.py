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
# Splits on apostrophes, keeping the apostrophes as separators (odd indexes).
_APOSTROPHE_SPLIT_RE = re.compile(r"(['\u2019])")


def _format_segment(segment, capitalize):
    """Case one apostrophe-free segment. Acronyms are always uppercased."""
    upper = segment.upper()
    if upper in _ACRONYMS:
        return upper
    if capitalize:
        return segment[:1].upper() + segment[1:].lower()
    return segment.lower()


def _format_word(word, capitalize):
    """Case one word. The first segment follows the capitalize flag; later
    segments (after an apostrophe) are capitalized only if longer than two
    characters, so clitics such as 's, 't, 're stay lowercase while names
    such as O'Neil and rock'n'roll keep their internal capitals."""
    pieces = _APOSTROPHE_SPLIT_RE.split(word)
    out = []
    for idx, piece in enumerate(pieces):
        if idx % 2:  # apostrophe separator, keep as-is
            out.append(piece)
            continue
        cap = capitalize if idx == 0 else len(piece) > 2
        out.append(_format_segment(piece, cap))
    return "".join(out)


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or
        immediately after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between. The after-colon rule
        applies only to the first part of a hyphenated word.
      * Listed acronyms are rendered uppercase.
      * Attached punctuation is preserved.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")
    if any(unicodedata.category(ch) in ("Cc", "Cs") and not ch.isspace() for ch in x):
        raise ValueError("input contains control or unpaired surrogate characters")

    text = " ".join(x.split())
    if not text:
        raise ValueError("input must contain at least one non-whitespace character")
    if not _WORD_RE.search(text):
        raise ValueError("input must contain at least one letter or digit")

    # Collect every word with its position, whether it is an edge part of a
    # hyphenated word, and whether it is the first part immediately after a colon.
    parts = []
    for group in _GROUP_RE.finditer(text):
        cores = list(_WORD_RE.finditer(group.group()))
        count = len(cores)
        after_colon = text[:group.start()].rstrip().endswith(":")
        for idx, core in enumerate(cores):
            edge = count > 1 and idx in (0, count - 1)
            parts.append((
                group.start() + core.start(),
                group.start() + core.end(),
                edge,
                after_colon and idx == 0,
            ))

    last = len(parts) - 1
    pieces = []
    cursor = 0
    for i, (start, end, edge, after_colon) in enumerate(parts):
        word = text[start:end]
        base = _APOSTROPHE_SPLIT_RE.split(word, maxsplit=1)[0]
        capitalize = (
            i == 0
            or i == last
            or edge
            or after_colon
            or base.lower() not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)