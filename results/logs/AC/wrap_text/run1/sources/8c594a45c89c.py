def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines. A word longer than
    ``width`` is first broken at its existing hyphens (each hyphen stays at
    the end of its piece). Any piece still longer than ``width`` is
    hard-split every ``width`` characters. Every resulting piece is a
    separate token, so pieces from a broken word are space-separated when
    they share a line.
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

    # Build the list of tokens (pieces). Every piece is nonempty.
    pieces = []
    for word in text.split():
        if len(word) <= width:
            pieces.append(word)
            continue
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        # Every non-hyphen character and every hyphen is covered by a match.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still longer than width.
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    if not pieces:
        return ""

    # Greedy line packing: every token is separated from the next by one space.
    lines = []
    current = pieces[0]
    for piece in pieces[1:]:
        if len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)