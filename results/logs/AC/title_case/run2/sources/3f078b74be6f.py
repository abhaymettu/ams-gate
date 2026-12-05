import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word is a run of letters/digits (underscore excluded), optionally joined by
# hyphens or apostrophes (straight or curly) to further runs.
_WORD_RE = re.compile(r"[^\W_]+(?:(?:-+|['\u2019])[^\W_]+)*")
# Splitting on hyphen runs keeps the separators at odd indices.
_HYPHEN_SPLIT_RE = re.compile(r"(-+)")
_APOSTROPHE_RE = re.compile(r"['\u2019]")


def _case_piece(piece, capitalize):
    """Case one hyphen-free piece, which may contain apostrophes."""
    head = _APOSTROPHE_RE.split(piece, maxsplit=1)[0]
    if head.upper() in _UPPERCASE_WORDS:
        return head.upper() + piece[len(head):].lower()
    if capitalize:
        return piece[:1].upper() + piece[1:].lower()
    return piece.lower()


def _case_word(word, forced):
    """Case one word token. `forced` means first, last, or immediately after a colon."""
    parts = _HYPHEN_SPLIT_RE.split(word)
    slots = [i for i in range(0, len(parts), 2) if parts[i]]  # content pieces only
    hyphenated = len(slots) > 1
    ends = {slots[0], slots[-1]}

    for i in slots:
        if hyphenated:
            # First and last part are always capitalized; inner parts follow the small-word rule.
            capitalize = i in ends or parts[i].lower() not in _SMALL_WORDS
        else:
            capitalize = forced or parts[i].lower() not in _SMALL_WORDS
        parts[i] = _case_piece(parts[i], capitalize)
    return "".join(parts)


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

    last = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between words, copied verbatim
        out.append(gap)
        # A colon anywhere in the gap means this word immediately follows a colon.
        after_colon = ":" in gap
        forced = idx == 0 or idx == last or after_colon
        out.append(_case_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])  # trailing punctuation

    return "".join(out)