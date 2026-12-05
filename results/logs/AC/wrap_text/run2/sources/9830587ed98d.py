def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words on a line and newlines between lines.

    A word longer than `width` is first broken after existing hyphens (the
    hyphen stays on its piece). Any piece still longer than `width` is
    hard-split every `width` characters. The pieces of one word are joined
    with no space between them, so they are only separated by a line break.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each unit is (chunk, glued). glued=False means the chunk starts a new
    # word and is separated from the preceding content by one space.
    # glued=True means the chunk continues the previous piece of the same
    # word and attaches with no space.
    units = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            units.append((word, False))
            continue
        first = True
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Hard-split pieces that are still too long.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                units.append((chunk, not first))
                first = False

    # Greedy packing.
    lines = []
    current = None
    for chunk, glued in units:
        if current is None:
            current = chunk
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(chunk) <= width:
            current += sep + chunk
        else:
            lines.append(current)
            current = chunk
    if current is not None:
        lines.append(current)
    return "\n".join(lines)