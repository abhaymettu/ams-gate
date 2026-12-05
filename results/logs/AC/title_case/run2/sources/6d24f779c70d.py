import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of word characters, optionally joined by inner hyphens or apostrophes
# (e.g. "well-known", "don't"). Everything between words is kept verbatim.
_WORD_RE = re.compile(r"\w+(?:[-'\u2019]\w+)*")
_POSSESSIVE_RE = re.compile(r"['\u2019][sS]$")


def _uppercase_form(piece):
    """Return the uppercase form if piece is an acronym (optionally with 's), else None."""
    base = _POSSESSIVE_RE.sub("", piece)
    if base and base.upper() in _UPPERCASE_WORDS:
        return base.upper() + piece[len(base):]
    return None


def _case_piece(piece, capitalize):
    if capitalize:
        return piece[:1].upper() + piece[1:].lower()
    return piece.lower()


def _format_word(word, forced):
    """Case one word. `forced` means first/last word of the title or right after a colon."""
    pieces = word.split("-")
    is_hyphenated = len(pieces) > 1
    out = []
    for j, piece in enumerate(pieces):
        special = _uppercase_form(piece)
        if special is not None:
            out.append(special)
            continue
        if is_hyphenated:
            # First and last parts are always capitalized; inner parts follow the small-word list.
            edge = j == 0 or j == len(pieces) - 1
            capitalize = edge or piece.lower() not in _SMALL_WORDS
        else:
            # Single word: small words stay lowercase unless forced.
            capitalize = forced or piece.lower() not in _SMALL_WORDS
        out.append(_case_piece(piece, capitalize))
    return "-".join(out)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces and trim the ends.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")
    if not any(ch.isalnum() for ch in text):
        raise ValueError("x must contain at least one letter or digit")

    matches = list(_WORD_RE.finditer(text))
    last = len(matches) - 1

    out = []
    pos = 0
    for k, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between the previous word and this one
        out.append(gap)
        after_colon = k > 0 and ":" in gap
        forced = k in (0, last) or after_colon
        out.append(_format_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])  # trailing punctuation, preserved

    return "".join(out)