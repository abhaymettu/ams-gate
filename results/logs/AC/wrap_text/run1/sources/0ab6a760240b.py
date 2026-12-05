def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than ``width`` is broken first at its existing hyphens (each
    hyphen stays at the end of its piece). Any piece still longer than ``width``
    is hard-split every ``width`` characters. Every resulting piece is then
    treated as a separate token for packing.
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

    # Build the list of tokens. Every token has length <= width.
    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # The alternation covers every character exactly once.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    # Greedy line packing: tokens on a line are separated by one space.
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