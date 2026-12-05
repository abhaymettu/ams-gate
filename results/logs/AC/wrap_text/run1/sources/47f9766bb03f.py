def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, separated by single
    spaces. A word longer than ``width`` is broken first at its existing
    hyphens (the hyphen stays at the end of its piece). Any piece still longer
    than ``width`` is hard-split every ``width`` characters. Every resulting
    piece is then treated as an independent token.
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

    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # The pattern covers every character, and no segment is empty.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                tokens.append(segment[start:start + width])

    if not tokens:
        return ""

    # Greedy line packing: tokens on the same line are separated by one space.
    lines = []
    current = tokens[0]
    for piece in tokens[1:]:
        if len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)