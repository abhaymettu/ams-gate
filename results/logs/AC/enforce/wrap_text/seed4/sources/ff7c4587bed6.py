def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, with single spaces between tokens
    on a line and newlines between lines.

    A word longer than `width` is first split after each existing hyphen (the
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split into chunks of `width` characters, with a shorter final chunk
    if needed. Each resulting piece or chunk is then packed like a word.

    Raises TypeError for a non-tuple x, a wrong-length tuple, a non-str text, or
    a non-int width (bool is rejected). Raises ValueError for width <= 0.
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

    # Build the token stream. Every token is non-empty and at most `width` long.
    # A hyphen-terminated run, or a trailing hyphen-free run, is one piece.
    piece_re = re.compile(r"[^-]*-|[^-]+")
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in piece_re.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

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