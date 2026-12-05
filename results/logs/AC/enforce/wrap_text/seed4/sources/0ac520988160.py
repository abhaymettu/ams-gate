def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters. Words are separated by single
    spaces within a line and lines are separated by newlines.

    A word longer than `width` is split into fragments: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still longer
    than `width` is hard-split every `width` characters. Fragments of the same
    original word are joined with no space between them, even when they end up
    on different lines.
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

    # Each item is (fragment, glued). glued=True means the fragment continues the
    # previous fragment of the same original word, so no space separates them.
    items = []
    for word in text.split():
        if len(word) <= width:
            items.append((word, False))
            continue
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                frags = [piece]
            else:
                frags = [piece[i:i + width] for i in range(0, len(piece), width)]
            for frag in frags:
                items.append((frag, not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for frag, glued in items:
        if not current:
            current = frag
        elif glued:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        elif len(current) + 1 + len(frag) <= width:
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)