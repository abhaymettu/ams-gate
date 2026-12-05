def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Fragments of one broken word are joined
    with no space between them; only distinct words are separated by a space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (fragment, begins_word). begins_word is True when the
    # fragment starts a new source word, so it must be separated from the
    # previous content by a space. Continuation fragments of the same word
    # are joined directly.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, True))
            continue
        first = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append((piece[i:i + width], first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, begins_word in tokens:
        if not current:
            current = frag
            continue
        sep = " " if begins_word else ""
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)