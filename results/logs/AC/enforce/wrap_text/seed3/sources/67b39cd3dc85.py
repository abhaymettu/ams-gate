import re

_PIECE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, joined by single spaces
    within a line and newlines between lines. A word longer than `width` is
    first broken at existing hyphens (each hyphen stays at the end of its
    piece). Any piece still longer than `width` is hard-split every `width`
    characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple of (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build tokens; every token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        # The pattern covers every character of the word, so no text is lost.
        for piece in _PIECE.findall(word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                tokens.append(piece[start:start + width])

    # Greedy line packing. `parts` holds the current line's tokens and
    # `length` is its length including single-space separators.
    lines = []
    parts = []
    length = 0
    for token in tokens:
        if not parts:
            parts = [token]
            length = len(token)
        elif length + 1 + len(token) <= width:
            parts.append(token)
            length += 1 + len(token)
        else:
            lines.append(" ".join(parts))
            parts = [token]
            length = len(token)
    if parts:
        lines.append(" ".join(parts))

    return "\n".join(lines)