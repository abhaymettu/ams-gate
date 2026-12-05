def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines.

    A word longer than width is first broken at its hyphens, with each hyphen
    kept at the end of its piece. Any piece still longer than width is then
    hard-split every width characters.

    Raises TypeError for a malformed input and ValueError for a non-positive
    width.
    """
    import re

    # Validate the input.
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the unbreakable units to pack. Every unit is non-empty, and the
    # hyphen pattern covers every character of a word, so no text is lost.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")
    tokens = []
    for word in text.split():  # split() also collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break at existing hyphens first; each hyphen stays at the end of its piece.
        for piece in hyphen_piece.findall(word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join with one space while the line still fits.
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