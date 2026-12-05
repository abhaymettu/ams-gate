def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters. Pieces from the same word are joined
    without a space, so a split word never gains spaces inside it.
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

    # Each token is (chunk, glued). glued=True means the chunk continues the
    # previous chunk of the same word and must be joined with no space.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        first_in_word = True
        for piece in pieces:
            if not piece:
                continue
            # Pieces that already fit yield a single chunk; longer pieces are
            # hard-split every `width` characters.
            for i in range(0, len(piece), width):
                chunk = piece[i:i + width]
                tokens.append((chunk, not first_in_word))
                first_in_word = False

    # Greedy packing.
    lines = []
    current = ""
    for chunk, glued in tokens:
        if not current:
            current = chunk
        elif glued:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
        else:
            if len(current) + 1 + len(chunk) <= width:
                current += " " + chunk
            else:
                lines.append(current)
                current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)