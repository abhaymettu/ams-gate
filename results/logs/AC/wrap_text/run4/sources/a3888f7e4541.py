def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed, and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces inside a line and newlines between lines.

    A word longer than `width` is first broken at its existing hyphens; each
    piece keeps its trailing hyphen and becomes a separate packable token.
    Any piece still longer than `width` is hard-split every `width` characters.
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

    # Build the token sequence to pack. str.split() with no argument also
    # collapses every run of whitespace and drops leading/trailing whitespace.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        # Only the final part may be empty (word ends with "-"), so skip it.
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

    # Greedy packing: append the next token to the current line if it fits
    # with a single separating space; otherwise start a new line.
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