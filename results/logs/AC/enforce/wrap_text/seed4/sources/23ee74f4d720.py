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

    # Build the stream of tokens to pack. Every token is non-empty and fits in `width`.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy line packing. `used` is the length of " ".join(line).
    lines = []
    line = []
    used = 0
    for tok in tokens:
        if not line:
            line.append(tok)
            used = len(tok)
        elif used + 1 + len(tok) <= width:
            line.append(tok)
            used += 1 + len(tok)
        else:
            lines.append(" ".join(line))
            line = [tok]
            used = len(tok)
    if line:
        lines.append(" ".join(line))

    return "\n".join(lines)