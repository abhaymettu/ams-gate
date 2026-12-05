def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters. Every resulting piece is treated as a separate
    token, so pieces share a line only with a single space between them.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    words = text.split()
    if not words:
        return ""

    # Build the token list. A word that fits is one token. An overlong word is
    # cut at its hyphens (each hyphen stays on its piece), and any piece still
    # longer than width is hard-split into chunks of at most width characters.
    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing: tokens on the same line are separated by one space.
    lines = []
    current = ""
    for piece in pieces:
        if not current:
            current = piece
        elif len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)