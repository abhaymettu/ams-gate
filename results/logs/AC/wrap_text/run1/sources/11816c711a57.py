def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters. Pieces that come from different hyphen segments
    of the same word are separated by a space when they share a line; only the
    continuation chunks of a single hard split join directly.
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

    # Each token is (piece, space_before). A piece that begins a word or a
    # hyphen segment is preceded by a space when on the same line; a
    # continuation chunk of a hard split joins its predecessor directly.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            # Hard-split any segment that is still too long.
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