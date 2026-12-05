def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at its hyphens (each
    piece keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters.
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

    # Build the sequence of tokens to pack. Every token is non-empty and at
    # most `width` characters, so no token can overflow a line on its own.
    tokens = []
    for word in text.split():  # str.split() also collapses whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        for piece in pieces:
            if not piece:  # trailing hyphen leaves an empty final part
                continue
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    # Greedy packing: join tokens with single spaces while they fit.
    lines = []
    current = ""
    for tok in tokens:
        if not current:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)

    return "\n".join(lines)