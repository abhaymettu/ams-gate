def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    inside a line and newlines between lines. A word longer than `width` is
    first broken after existing hyphens (the hyphen stays on its piece), and
    any piece still longer than `width` is hard-split every `width` characters.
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

    # Build the list of unbreakable tokens.
    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue

        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # The pieces concatenate back to the original word, all non-empty.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        # Hard-split any piece that is still longer than width.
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