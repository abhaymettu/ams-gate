def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Fragments of the same word are joined
    without a space; fragments of different words are joined with one space.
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

    # Each unit is (fragment, glued). glued=True means the fragment continues
    # the previous fragment of the same word, so no space is placed between them.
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
    current = ""
    for frag, glued in units:
        sep = "" if glued else " "
        if current and len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            if current:
                lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)