def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, separated by single
    spaces within a line. A word longer than ``width`` is split into pieces at
    its existing hyphens (each hyphen stays at the end of its piece). Each such
    piece is treated as a separate token, so pieces are space-separated when
    they share a line. Any piece still longer than ``width`` is hard-split every
    ``width`` characters; those chunks are joined directly to each other.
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
    # - Every word, and every hyphen-delimited piece of a long word, starts a
    #   new token that is separated from the previous token by a space.
    # - Hard-split chunks after the first chunk of a piece are joined directly
    #   to the preceding chunk (no space).
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Each match ends at a hyphen or at the end of the word; never empty.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for i, start in enumerate(range(0, len(segment), width)):
                tokens.append((segment[start:start + width], i == 0))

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