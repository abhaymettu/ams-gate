def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters.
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

    # Each token is (piece, space_before). Pieces from different words are
    # separated by a space; pieces from the same word are joined directly.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        first = True
        for segment in segments:
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, first))
                first = False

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