def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. Pieces on the same
    line are separated by a single space; pieces on different lines are
    separated by a newline. A word longer than ``width`` is broken first at
    its existing hyphens (the hyphen stays at the end of its piece), and any
    piece still longer than ``width`` is hard-split every ``width`` characters.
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

    # Build the list of pieces. Every piece is non-empty and at most ``width``
    # characters long. Words that fit stay whole; longer words are broken at
    # hyphens, and any segment still too long is hard-split into chunks.
    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        # Each segment ends with its hyphen, except possibly the last one.
        # The segments concatenate back to the original word.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing: a piece joins the current line with one space
    # if it fits within ``width``; otherwise it starts a new line.
    # A chunk of full width always occupies its own line, so using one
    # separator rule for all pieces does not change where breaks fall.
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