import operator
import re

_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple of (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool):
        raise TypeError("width must be an int")
    try:
        width = operator.index(width)
    except TypeError:
        raise TypeError("width must be an int") from None
    if width <= 0:
        raise ValueError("width must be positive")

    # Build tokens; every token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        # The pattern covers every character and never matches empty text.
        for piece in _PIECE_RE.findall(word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                tokens.append(piece[start:start + width])

    # Greedy line packing.
    lines = []
    current = ""
    for token in tokens:
        if not current:
            current = token
        elif len(current) + 1 + len(token) <= width:
            current += " " + token
        else:
            lines.append(current)
            current = token
    if current:
        lines.append(current)

    return "\n".join(lines)