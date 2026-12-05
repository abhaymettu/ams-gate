def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Fragments of one broken word are joined
    with no space between them, even when they land on the same line.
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

    # Each unit is (fragment, glue). glue=False means the fragment starts a new
    # word and is separated from the previous content by a space; glue=True
    # means it continues the previous word and is attached with no space.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, False))
            continue
        first = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                units.append((piece[i:i + width], not first))
                first = False

    # Greedy packing.
    lines = []
    current = None
    for frag, glue in units:
        if current is None:
            current = frag
        elif glue:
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