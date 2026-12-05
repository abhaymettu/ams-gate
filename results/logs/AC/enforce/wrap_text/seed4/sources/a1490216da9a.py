def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than `width` is first split after each existing hyphen (the
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split every `width` characters.
    """
    import re

    # --- Validation -------------------------------------------------------
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each piece is a run ending in a hyphen, or a trailing hyphen-free run.
    # Every character belongs to exactly one piece and no piece is empty.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    # --- Build tokens; every token has length <= width --------------------
    tokens = []
    for word in text.split():  # str.split() collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_piece.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # --- Greedy line packing ----------------------------------------------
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