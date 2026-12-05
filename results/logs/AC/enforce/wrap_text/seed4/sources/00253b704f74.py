def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def split_long(word):
        # Cut after every hyphen. The pieces concatenate back to `word`,
        # and none is empty.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        # Pieces that still exceed `width` are hard-split into chunks of `width`.
        tokens = []
        for piece in pieces:
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return tokens

    # Collapse whitespace and build the stream of tokens. Each token fits in `width`.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
        else:
            tokens.extend(split_long(word))

    # Greedy line packing.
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