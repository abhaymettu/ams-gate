import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of word characters, optionally joined by apostrophes (e.g. "don't").
_WORD_RE = re.compile(r"\w+(?:['\u2019]\w+)*")
# At least one letter or digit must be present for the title to be valid.
_HAS_WORD_RE = re.compile(r"[^\W_]")


def _is_hyphen_join(gap):
    """True when the text between two words joins them into one hyphenated word."""
    return "-" in gap and " " not in gap


def _format_word(word, strong, edge):
    """Format one bare word.

    `strong` means the word is the first or last word of the title, or follows
    a colon. `edge` means it is the first or last part of a hyphenated word.
    Either forces capitalization instead of the small-word rule.
    """
    upper = word.upper()
    if upper in _ACRONYMS:
        return upper
    lower = word.lower()
    if lower in _SMALL_WORDS and not (strong or edge):
        return lower
    return lower[:1].upper() + lower[1:]


def solve(x):
    """Format a string as a title in title case with the given style rules.

    Raises:
        TypeError: if x is not a string.
        ValueError: if x contains no words after whitespace is collapsed,
            or if it contains no letters or digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")

    normalized = " ".join(x.split())
    if not normalized:
        raise ValueError("title must contain at least one word")
    if not _HAS_WORD_RE.search(normalized):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(_WORD_RE.finditer(normalized))
    if not matches:
        raise ValueError("title must contain at least one word")

    # gaps[i] is the non-word text before word i; gaps[0] is the leading text.
    # trailing is the non-word text after the last word.
    gaps = []
    prev_end = 0
    for m in matches:
        gaps.append(normalized[prev_end:m.start()])
        prev_end = m.end()
    trailing = normalized[prev_end:]

    last = len(matches) - 1
    pieces = [gaps[0]]
    for i, m in enumerate(matches):
        join_prev = i > 0 and _is_hyphen_join(gaps[i])
        join_next = i < last and _is_hyphen_join(gaps[i + 1])
        strong = i == 0 or i == last or ":" in gaps[i]
        # First or last part of a hyphenated word: joined on exactly one side.
        edge = join_prev != join_next
        pieces.append(_format_word(m.group(), strong, edge))
        pieces.append(gaps[i + 1] if i < last else trailing)

    return "".join(pieces)