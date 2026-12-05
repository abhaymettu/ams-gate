def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Pieces of the same broken word are
    joined without a space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each unit is (piece, attached). attached=True means the piece continues
    # the previous unit of the same word, so no space is inserted before it.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, False))
            continue
        first = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                units.append((piece[i:i + width], not first))
                first = False

    # Greedy packing: attach with a space between words, or with nothing
    # between pieces of the same word, while the line stays within width.
    lines = []
    current = ""
    for piece, attached in units:
        if not current:
            current = piece
            continue
        sep = "" if attached else " "
        if len(current) + len(sep) + len(piece) <= width:
            current += sep + piece
        else:
            lines.append(current)
            current = piece
    if current:
        lines.append(current)

    return "\n".join(lines)