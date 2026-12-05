import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by internal hyphens or apostrophes.
# Everything between words (spaces, brackets, commas, colons, etc.) is kept as-is.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'’][^\W_]+)*")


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

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")
    first, last = 0, len(matches) - 1

    out = []
    prev_end = 0
    for idx, m in enumerate(matches):
        gap = text[prev_end:m.start()]          # punctuation/space before this word
        after_colon = ":" in gap
        forced = idx in (first, last) or after_colon
        word = m.group()
        parts = word.split("-")

        if len(parts) > 1:
            # Hyphenated: first and last parts always capitalized;
            # inner parts follow the small-word rule.
            last_part = len(parts) - 1
            cased = []
            for j, part in enumerate(parts):
                if j in (0, last_part):
                    capitalize = True
                else:
                    capitalize = part.lower() not in _SMALL_WORDS
                cased.append(_case_piece(part, capitalize))
            new_word = "-".join(cased)
        else:
            # Single word: small words stay lowercase unless first, last,
            # or immediately after a colon.
            new_word = _case_piece(word, forced or word.lower() not in _SMALL_WORDS)

        out.append(gap + new_word)
        prev_end = m.end()

    out.append(text[prev_end:])  # trailing punctuation
    return "".join(out)