def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Pieces of one split word are rejoined without a space when they share a line.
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

    # Each token is (chunk, glued). `glued` means the chunk continues the same
    # word as the previous token, so it must be joined to it with no space.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece longer than width; shorter pieces yield one chunk.
            for start in range(0, len(piece), width):
                tokens.append((piece[start:start + width], not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, glued in tokens:
        if not current:
            current = chunk
        elif glued:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
        elif len(current) + 1 + len(chunk) <= width:
            current += " " + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)