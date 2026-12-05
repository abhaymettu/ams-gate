def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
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

    # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
    # Every character belongs to exactly one piece and no piece is empty.
    piece_re = re.compile(r"[^-]*-|[^-]+")

    # Build the stream of tokens to pack. Each token fits within `width`.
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

    # Greedy line packing. Track the used length to avoid re-measuring lines.
    lines = []
    line_words = []
    used = 0
    for tok in tokens:
        if not line_words:
            line_words = [tok]
            used = len(tok)
        elif used + 1 + len(tok) <= width:
            line_words.append(tok)
            used += 1 + len(tok)
        else:
            lines.append(" ".join(line_words))
            line_words = [tok]
            used = len(tok)
    if line_words:
        lines.append(" ".join(line_words))

    return "\n".join(lines)