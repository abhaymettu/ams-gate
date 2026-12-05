def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than `width` is first broken after each existing hyphen
    (the hyphen stays at the end of its piece). Any piece still longer than
    `width` is hard-split into chunks of `width` characters.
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

    # Build the list of tokens that packing treats as units.
    tokens = []
    for word in text.split():  # str.split() collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> ["a-", "-", "b"]; "a-" -> ["a-"]; "-a" -> ["-", "a"].
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])
        # Hard-split every piece into chunks of at most `width` characters.
        # A piece that already fits yields exactly one chunk.
        for piece in pieces:
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: single spaces within a line, newlines between lines.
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