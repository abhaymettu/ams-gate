def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and the resulting
    words are packed greedily into lines of at most ``width`` characters,
    separated by single spaces within a line and newlines between lines.

    A word longer than ``width`` is broken into pieces: first at its existing
    hyphens (each hyphen stays at the end of its piece), then any piece still
    longer than ``width`` is hard-split every ``width`` characters. Every
    resulting piece is packed as an individual token, so pieces from the same
    broken word may share a line, separated by a space.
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
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                tokens.append(segment[start:start + width])

    if not tokens:
        return ""

    # Greedy line packing: every token is separated from its neighbour by one space.
    lines = []
    current = ""
    for piece in tokens:
        if not current:
            current = piece
        elif len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)