def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters.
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

    # Build the list of unbreakable units to pack. Every token is non-empty
    # and at most `width` characters long.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing. `parts` holds the tokens on the current line and `used`
    # tracks the length of " ".join(parts) so it never needs recomputing.
    lines = []
    parts = []
    used = 0
    for tok in tokens:
        if not parts:
            parts.append(tok)
            used = len(tok)
        elif used + 1 + len(tok) <= width:
            parts.append(tok)
            used += 1 + len(tok)
        else:
            lines.append(" ".join(parts))
            parts = [tok]
            used = len(tok)
    if parts:
        lines.append(" ".join(parts))

    return "\n".join(lines)