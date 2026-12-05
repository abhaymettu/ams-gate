def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than `width` is first split after each existing hyphen (the
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split every `width` characters. Pieces that come from the same
    word are glued together with no space between them; a space separates
    pieces from different words.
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

    # Build tokens as (chunk, glue) pairs. Each chunk fits within `width`.
    # glue=True means the chunk continues the previous chunk's word, so it is
    # joined to it with no space; glue=False means a space separates them.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                tokens.append((chunk, not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for tok, glue in tokens:
        if not current:
            current = tok
        elif glue:
            if len(current) + len(tok) <= width:
                current += tok
            else:
                lines.append(current)
                current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)

    return "\n".join(lines)