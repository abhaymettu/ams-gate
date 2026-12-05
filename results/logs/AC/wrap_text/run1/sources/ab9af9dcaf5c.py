def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than ``width`` is split into tokens:
      * first at its existing hyphens, each hyphen kept at the end of its piece;
        each such piece is a separate token (separated by a space when on the
        same line as its neighbour);
      * any piece still longer than ``width`` is hard-split every ``width``
        characters. The chunks of one piece are joined directly, not by spaces.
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

    # Each token is (piece, space_before). Every token is at most `width` long.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Hyphen-delimited pieces; each hyphen stays at the end of its piece.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split the piece. Only its first chunk takes a leading space;
            # later chunks are glued to the chunk before them.
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, start == 0))

    # Greedy line packing.
    lines = []
    current = ""
    for piece, space_before in tokens:
        if not current:
            current = piece
        elif len(current) + (1 if space_before else 0) + len(piece) <= width:
            current += (" " if space_before else "") + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)