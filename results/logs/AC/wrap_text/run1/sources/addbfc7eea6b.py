def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. Pieces are separated
    by single spaces within a line and newlines between lines. A word longer
    than ``width`` is broken first at its existing hyphens (the hyphen stays at
    the end of its piece), and any piece still longer than ``width`` is
    hard-split every ``width`` characters.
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

    # Every piece is a token separated from its neighbours by one space when
    # they share a line. A word that fits is one piece; a longer word is split
    # at hyphens (hyphen kept at the end of its piece), and any piece still
    # longer than width is hard-split every width characters.
    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing.
    lines = []
    current = None
    for piece in pieces:
        if current is None:
            current = piece
        elif len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)