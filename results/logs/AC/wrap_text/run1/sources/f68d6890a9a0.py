def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between words on a line and newlines between lines.

    A word longer than ``width`` is first broken at its existing hyphens; each
    hyphen stays at the end of its piece, and pieces from the same word that
    share a line are separated by a space. Any piece still longer than
    ``width`` is hard-split every ``width`` characters, and those continuation
    chunks are joined directly with no space.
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

    # Each token is (piece, space_before).
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Hyphen-terminated segments; every character belongs to exactly one.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            # Hard-split any segment still too long. The first chunk of each
            # segment starts a new hyphen piece (space before it); continuation
            # chunks are glued to the chunk before them.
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