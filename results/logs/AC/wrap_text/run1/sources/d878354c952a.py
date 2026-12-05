def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than ``width`` is split into pieces at its existing hyphens
    (each hyphen stays at the end of its piece). Any piece still longer than
    ``width`` is hard-split every ``width`` characters. Pieces of a split word
    are treated as separate tokens, so they are space-separated when they
    share a line.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    words = text.split()
    if not words:
        return ""

    # Build the token list. Every token is at most `width` characters long.
    # Hard-split chunks are always full width except the last, so they never
    # share a line with the preceding chunk; joining all tokens with a single
    # space therefore never inserts a space inside a hard-split run.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append(word)
            continue
        # Each match ends at a hyphen (or at the end of the word); every
        # character of the word is covered exactly once.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                tokens.append(segment[start:start + width])

    # Greedy line packing.
    lines = []
    current = tokens[0]
    for piece in tokens[1:]:
        if len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)