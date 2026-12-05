def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces inside a line and newlines between lines.

    A word longer than `width` is first broken at existing hyphens; each
    piece keeps its trailing hyphen. Any piece still longer than `width` is
    hard-split every `width` characters. Pieces are then packed like words.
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

    # Build the sequence of tokens to pack greedily.
    tokens = []
    for word in text.split():  # str.split() with no args collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue

        # Hyphens are preferred break points; each piece keeps its hyphen.
        # Only the final part can be empty (word ending in "-"), so skip it.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy packing: append tokens to the current line while they fit.
    lines = []
    current = None
    for tok in tokens:
        if current is None:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current is not None:
        lines.append(current)

    return "\n".join(lines)