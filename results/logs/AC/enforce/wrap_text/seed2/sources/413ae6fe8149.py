def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def hyphen_pieces(word):
        # Cut after every hyphen so the hyphen stays at the end of its piece.
        # Empty pieces never occur, so every returned piece is non-empty.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])
        return pieces

    # Build the list of units to pack. Each unit has length 1..width.
    tokens = []
    for word in text.split():  # split() also collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_pieces(word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join with a single space while the line still fits.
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