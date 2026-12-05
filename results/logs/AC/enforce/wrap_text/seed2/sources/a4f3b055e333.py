def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Pieces of one broken word are joined
    with no space between them; separate words are joined with one space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (piece, glued). A glued piece continues the previous token's
    # word with no separator; an unglued piece begins a new word.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append((piece[i:i + width], not first))
                first = False

    # Greedy packing. A glued token joins with no separator, otherwise with one space.
    lines = []
    current = None
    for tok, glued in tokens:
        if current is None:
            current = tok
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(tok) <= width:
            current += sep + tok
        else:
            lines.append(current)
            current = tok
    if current is not None:
        lines.append(current)

    return "\n".join(lines)