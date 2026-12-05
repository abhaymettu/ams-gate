import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by internal apostrophes
# and hyphens. Everything between words (spaces, leading/trailing punctuation,
# colons) is left untouched.
_WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*(?:-[^\W_]+(?:['’][^\W_]+)*)*")


def _case_piece(piece, capitalize):
    if piece.upper() in _UPPERCASE_WORDS:
        return piece.upper()
    if capitalize:
        return piece[:1].upper() + piece[1:].lower()
    return piece.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    text = " ".join(x.split())  # collapse all whitespace to single spaces
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last_index = len(matches) - 1
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/whitespace between words, kept verbatim
        out.append(gap)

        # A word is "immediately after a colon" if a colon sits in the gap before it.
        after_colon = idx > 0 and ":" in gap
        is_edge = idx == 0 or idx == last_index or after_colon

        pieces = m.group().split("-")
        cased = []
        for j, piece in enumerate(pieces):
            if len(pieces) == 1:
                # Single word: small words stay lowercase unless first, last,
                # or immediately after a colon.
                capitalize = is_edge or piece.lower() not in _SMALL_WORDS
            else:
                # Hyphenated: first and last parts are always capitalized;
                # inner parts follow the small-word rule.
                capitalize = (j == 0 or j == len(pieces) - 1
                              or piece.lower() not in _SMALL_WORDS)
            cased.append(_case_piece(piece, capitalize))

        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])  # trailing punctuation, if any
    return "".join(out)