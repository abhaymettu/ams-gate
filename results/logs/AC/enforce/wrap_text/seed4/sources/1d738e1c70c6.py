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

    # Each match is either a run of non-hyphens ending in a hyphen, or a
    # trailing run of non-hyphens. Together they cover every character of the
    # word exactly once, and no match is empty.
    piece_re = re.compile(r"[^-]*-|[^-]+")

    def pieces_of(word):
        # Words that fit are kept whole, hyphens and all.
        if len(word) <= width:
            return [word]
        out = []
        for piece in piece_re.findall(word):
            if len(piece) <= width:
                out.append(piece)
            else:
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    # Every token is non-empty and at most `width` characters long.
    tokens = [tok for word in text.split() for tok in pieces_of(word)]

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