import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than `width` is first broken after existing hyphens (each
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split into chunks of `width` characters, and the final short chunk
    may share a line with following tokens.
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

    # Build the list of tokens. Each token is a unit that is never split
    # further during packing.
    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # The alternation covers every character, so the pieces rejoin to `word`.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Hard-split pieces that are still too long.
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    # Greedy packing: single spaces within a line, newlines between lines.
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