def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined without a space.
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

    # Each chunk is (fragment, glued). `glued` is True when the fragment continues
    # the previous fragment of the same word, so no space goes between them.
    chunks = []
    for word in text.split():
        # Split after each hyphen, keeping the hyphen at the end of its piece.
        # Every character lands in exactly one non-empty piece.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])

        first = True
        for piece in pieces:
            if len(piece) <= width:
                segments = [piece]
            else:
                segments = [piece[i:i + width] for i in range(0, len(piece), width)]
            for seg in segments:
                chunks.append((seg, not first))
                first = False

    # Greedy line packing.
    lines = []
    current = None
    for frag, glued in chunks:
        if current is None:
            current = frag
        elif glued:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        else:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
    if current is not None:
        lines.append(current)

    return "\n".join(lines)