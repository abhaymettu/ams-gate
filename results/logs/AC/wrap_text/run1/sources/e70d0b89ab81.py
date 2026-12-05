def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is split into hyphen-delimited segments (each hyphen stays at
    the end of its piece). Segments are treated as separate tokens, so pieces
    from different segments are separated by a single space when they share a
    line. Any segment still longer than ``width`` is hard-split every
    ``width`` characters; chunks of the same segment are joined directly.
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

    # Each token is (piece, space_before). A space precedes every word and every
    # hyphen-delimited segment; hard-split chunks within a segment follow the
    # previous chunk directly with no space.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Each segment ends with its hyphen, if it has one.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, start == 0))

    # Greedy line packing.
    lines = []
    current = ""
    for piece, space_before in tokens:
        if not current:
            current = piece
            continue
        sep = " " if space_before else ""
        if len(current) + len(sep) + len(piece) <= width:
            current += sep + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)