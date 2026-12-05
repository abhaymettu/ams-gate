def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.

    Pieces that come from the same original word are joined with no space
    between them, so the words' characters are preserved exactly.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (chunk, attach). attach=True means the chunk continues the
    # previous token's word, so it is joined with no space; otherwise it is
    # separated from the previous token by a single space.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphen-terminated pieces plus a trailing hyphen-free remainder.
        # Every character belongs to exactly one piece and no piece is empty.
        pieces = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))

        for i, p in enumerate(pieces):
            tokens.append((p, i > 0))

    # Greedy line packing.
    lines = []
    current = ""
    for tok, attach in tokens:
        if not current:
            current = tok
            continue
        sep = "" if attach else " "
        if len(current) + len(sep) + len(tok) <= width:
            current += sep + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)

    return "\n".join(lines)