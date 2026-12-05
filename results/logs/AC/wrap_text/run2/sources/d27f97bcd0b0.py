def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than `width` is first broken after its existing hyphens
    (each hyphen stays at the end of its piece). Any piece still longer than
    `width` is hard-split into chunks of `width` characters, the last chunk
    possibly shorter.
    """
    # ---- validation -------------------------------------------------------
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be a positive integer")

    # ---- helpers ----------------------------------------------------------
    def hyphen_pieces(word):
        """Split word after each '-', keeping the hyphen on its piece.

        Concatenating the returned pieces always reproduces `word`.
        """
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])
        return pieces

    def hard_split(piece):
        """Cut piece into consecutive chunks of at most `width` characters."""
        return [piece[i:i + width] for i in range(0, len(piece), width)]

    # ---- build the list of unbreakable tokens -----------------------------
    tokens = []
    for word in text.split():  # str.split() with no args collapses all whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_pieces(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(hard_split(piece))

    # ---- greedy packing ---------------------------------------------------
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