def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces
    within a line and newlines between lines.

    A word longer than `width` is split first at hyphens, each hyphen staying
    at the end of its piece (e.g. "a--b" -> "a-", "-", "b"). Any piece still
    longer than `width` is hard-split every `width` characters. Split pieces
    are then packed like ordinary words.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    import re

    # Build the token stream. Every token is non-empty and at most `width`
    # characters long.
    tokens = []
    for word in text.split():  # split() collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # The alternation covers every character: "[^-]*-" matches a run
        # ending in a hyphen, and "[^-]+" matches a trailing hyphen-free run.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    # Greedy packing.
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