def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters. All resulting pieces are separated by single
    spaces when they share a line and by newlines otherwise.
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

    # Build the list of pieces to pack. Every piece is separated from its
    # neighbour by a single space when they share a line.
    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # Every character of the word belongs to exactly one segment, and
        # segments are never empty.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long. Only the final
            # chunk can be shorter than width, so full-width chunks always
            # occupy their own line.
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing.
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