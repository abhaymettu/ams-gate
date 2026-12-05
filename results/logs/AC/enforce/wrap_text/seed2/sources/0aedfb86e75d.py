def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Pieces of one split word are joined
    with no separator; a space is used only between different words.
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

    # Units are (piece, starts_word). The first piece of a word is preceded
    # by a space when it shares a line with earlier text; the remaining
    # pieces of the same word are attached directly with no separator.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, True))
            continue
        first = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for i in range(0, len(segment), width):
                units.append((segment[i:i + width], first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for piece, starts_word in units:
        if not current:
            current = piece
        else:
            sep = " " if starts_word else ""
            if len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)

    return "\n".join(lines)