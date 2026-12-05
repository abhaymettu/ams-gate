def solve(x):
    """Wrap text to a fixed width measured in characters (len()).

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines. A word longer than
    `width` is first broken after each existing hyphen (the hyphen stays at
    the end of its piece). Any piece still longer than `width` is hard-split
    every `width` characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the list of tokens that must stay intact within a line.
    tokens = []
    for word in text.split():  # str.split() collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue

        # Break after each hyphen, keeping the hyphen at the end of its piece.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        # Hard-split any piece still too long. Slicing a piece that already
        # fits yields the piece itself, so no separate length check is needed.
        for piece in pieces:
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: single spaces within a line, newlines between lines.
    lines = []
    current = None
    for tok in tokens:
        if current is None:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current = current + " " + tok
        else:
            lines.append(current)
            current = tok
    if current is not None:
        lines.append(current)

    return "\n".join(lines)