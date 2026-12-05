def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters. Fragments of the same word are joined
    with no space when they share a line; separate words are joined with one
    space.
    """
    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (fragment, glued). A glued fragment continues the previous
    # fragment's word, so it is joined to it with no space.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        first = True
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Still too long: hard-split every `width` characters.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                tokens.append((chunk, not first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, glued in tokens:
        if not current:
            current = frag
        elif glued:
            # Same word: no separating space.
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        elif len(current) + 1 + len(frag) <= width:
            # New word on the same line: one space.
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)