def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. Lines are joined with newlines. A word longer than `width` is
    first broken at hyphens (each piece keeps its trailing hyphen). Any piece
    still longer than `width` is hard-split every `width` characters.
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

    def hyphen_pieces(word):
        # Each piece keeps its trailing hyphen; empty pieces (from a
        # trailing hyphen) are dropped.
        parts = word.split("-")
        pieces = [parts[i] + "-" for i in range(len(parts) - 1)]
        pieces.append(parts[-1])
        return [p for p in pieces if p]

    def hard_split(piece):
        return [piece[i:i + width] for i in range(0, len(piece), width)]

    # Build the sequence of tokens to pack greedily.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_pieces(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(hard_split(piece))

    # Every token must fit on a line by itself; this should always hold.
    for tok in tokens:
        if not tok or len(tok) > width:
            raise AssertionError("internal error: unusable token")

    # Greedy packing: join tokens with single spaces while they fit.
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