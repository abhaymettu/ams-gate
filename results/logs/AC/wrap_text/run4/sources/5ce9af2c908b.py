def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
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

    def split_long_word(word):
        """Split a word longer than `width` into tokens, each <= `width`."""
        parts = word.split("-")
        # Every part except the last gets its hyphen back, so every
        # hyphen-delimited piece keeps its trailing hyphen.
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:  # word ending in "-" leaves an empty last part
            pieces.append(parts[-1])

        out = []
        for piece in pieces:
            if len(piece) <= width:
                out.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    # Build the tokens to pack. str.split() also collapses whitespace runs.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
        else:
            tokens.extend(split_long_word(word))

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