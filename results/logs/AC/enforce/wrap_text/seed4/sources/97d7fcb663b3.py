def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than `width` is split into pieces: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. The pieces of a
    split word are packed contiguously, so pieces that share a line are joined
    with no space between them, and a space is only placed between different
    words.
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

    # Build (chunk, attached) tokens. Every chunk is non-empty and at most
    # `width` characters. `attached` is True when the chunk continues the
    # previous chunk's word and so must be joined to it with no space.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder.
        # Every character belongs to exactly one piece and no piece is empty.
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                tokens.append((piece[i:i + width], not first))
                first = False

    # Greedy line packing. Invariant: `current` always ends with the most
    # recently placed token, so an attached token can be joined directly.
    lines = []
    current = ""
    for chunk, attached in tokens:
        if not current:
            current = chunk
        elif attached:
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