def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Pieces from a split word may share a
    line with neighbouring words when they fit.

    Raises TypeError for a malformed input pair, a non-str text, or a
    non-int width (bool is rejected), and ValueError for width <= 0.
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

    # Each match is either "run of non-hyphens ending in a hyphen" or a
    # trailing run of non-hyphens. Together they cover every character.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    # Build the list of units to pack. Words that fit stay whole.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_piece.findall(word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join with a single space while the line fits.
    lines = []
    current = ""
    for tok in tokens:
        if not current:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)

    return "\n".join(lines)