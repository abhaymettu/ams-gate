def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Whole words on a line
    are separated by single spaces.

    A word longer than `width` is split into fragments. It is first broken at
    hyphens (each piece keeps its trailing hyphen). Any piece still longer than
    `width` is hard-split every `width` characters. Fragments of the same word
    are joined with no separator, even when they are placed on different
    lines, so a word is never given spurious internal spaces.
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

    # Each token is (fragment, joined). joined=True means the fragment continues
    # the previous fragment of the same word, so no space separates them.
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
            # A piece that fits yields one chunk; a longer piece is hard-split
            # every `width` characters.
            for i in range(0, len(piece), width):
                tokens.append((piece[i:i + width], not first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, joined in tokens:
        if not current:
            current = frag
        elif joined:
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
    if current:
        lines.append(current)

    return "\n".join(lines)