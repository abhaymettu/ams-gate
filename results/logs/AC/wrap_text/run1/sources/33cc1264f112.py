def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters. Every resulting piece is a separate token, so
    pieces are separated by single spaces when they share a line.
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

    # Build the list of tokens. Words that fit stay whole. Longer words are
    # split at hyphens (each hyphen stays on the end of its piece), and any
    # piece still longer than width is hard-split every width characters.
    pieces = []
    for word in text.split():
        if len(word) <= width:
            pieces.append(word)
            continue
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing: every token is separated from its neighbour by one space.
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
    if current:
        lines.append(current)

    return "\n".join(lines)