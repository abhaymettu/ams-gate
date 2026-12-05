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

    # Build the stream of tokens to pack. Each token has length 1..width.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Split after each hyphen; the hyphen stays at the end of its piece.
        # A hyphen-free trailing remainder becomes its own piece.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])
        # Hard-split each piece into chunks of at most `width` characters.
        for piece in pieces:
            for j in range(0, len(piece), width):
                tokens.append(piece[j:j + width])

    # Greedy line packing. Each line is a list of tokens with a running length.
    lines = []
    current = []
    current_len = 0
    for tok in tokens:
        if not current:
            current = [tok]
            current_len = len(tok)
        elif current_len + 1 + len(tok) <= width:
            current.append(tok)
            current_len += 1 + len(tok)
        else:
            lines.append(" ".join(current))
            current = [tok]
            current_len = len(tok)
    if current:
        lines.append(" ".join(current))

    return "\n".join(lines)