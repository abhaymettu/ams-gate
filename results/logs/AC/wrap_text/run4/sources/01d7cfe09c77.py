def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters. Pieces of the same word are joined
    without a space when they share a line.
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

    # Each token is (chunk, starts_word). starts_word is True for the first
    # chunk of a word, which must be separated from the previous word by a
    # space. Later chunks of the same word attach directly to the previous one.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, True))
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
                tokens.append((chunk, first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for tok, starts_word in tokens:
        if not current:
            current = tok
        elif starts_word:
            if len(current) + 1 + len(tok) <= width:
                current += " " + tok
            else:
                lines.append(current)
                current = tok
        else:
            if len(current) + len(tok) <= width:
                current += tok
            else:
                lines.append(current)
                current = tok
    if current:
        lines.append(current)

    return "\n".join(lines)