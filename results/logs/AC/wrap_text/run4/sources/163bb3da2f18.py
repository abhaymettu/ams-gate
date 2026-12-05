def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces and newlines between lines.

    A word longer than `width` is first broken at its existing hyphens; each
    piece keeps its trailing hyphen. Any piece still longer than `width` is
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

    def pieces_of(word):
        """Split one whitespace-free word into tokens no longer than width."""
        if len(word) <= width:
            return [word]

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        hyphen_pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]

        out = []
        for piece in hyphen_pieces:
            if not piece:
                continue
            if len(piece) <= width:
                out.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    # str.split() with no arguments also collapses all whitespace runs.
    tokens = [tok for word in text.split() for tok in pieces_of(word)]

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