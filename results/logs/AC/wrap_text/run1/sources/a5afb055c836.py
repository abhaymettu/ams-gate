def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between pieces on a line and newlines between lines.

    A word longer than ``width`` is broken into pieces first at its existing
    hyphens (each hyphen stays at the end of its piece). Any piece still longer
    than ``width`` is hard-split every ``width`` characters. Every piece is
    treated as a separate token, so pieces from the same broken word are
    separated by a space when they share a line.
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

    # Build the list of pieces. Every piece is nonempty and at most `width`
    # characters long.
    pieces = []
    for word in text.split():
        if len(word) <= width:
            pieces.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing: each piece is separated from the previous one on
    # the same line by a single space.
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