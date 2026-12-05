import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken after existing hyphens (the hyphen stays on the
    piece), and any piece still longer than `width` is hard-split every
    `width` characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the list of unbreakable tokens.
    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # Every character belongs to exactly one piece, and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Hard-split pieces that are still too long.
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy packing: single spaces within a line, newlines between lines.
    # `current` is None until the first token is placed, so no token is ever
    # mistaken for "empty" (tokens are never empty, but this keeps the logic explicit).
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