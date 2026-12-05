import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken after existing hyphens (the
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split every `width` characters.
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

    # Build the list of unbreakable tokens. str.split() with no arguments
    # collapses every run of whitespace and drops leading/trailing whitespace.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # Every character belongs to exactly one piece, and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split into chunks of at most `width`. A piece that already
            # fits yields a single chunk, equal to the piece itself.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join tokens with single spaces while the line fits,
    # otherwise start a new line. Tokens are never empty, so `current` is
    # empty only before the first token.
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