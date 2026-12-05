import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words on a line and newlines between lines.

    A word longer than `width` is split in two stages:
      1. At existing hyphens; each piece keeps its trailing hyphen.
      2. Any piece still longer than `width` is hard-split every `width`
         characters.
    Words that fit within `width` are never split, even if they contain hyphens.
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

    # Each piece is a run of non-hyphens plus its trailing hyphen, or a final
    # run with no hyphen. Pieces are never empty.
    piece_re = re.compile(r"[^-]*-|[^-]+")

    # Build tokens. Every token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in piece_re.findall(word):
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