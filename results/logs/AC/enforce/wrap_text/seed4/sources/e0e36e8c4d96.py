def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    """
    import re

    # Validate input.
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the tokens to pack. Every token is non-empty and fits within `width`.
    tokens = []
    for word in text.split():  # split() with no argument collapses all whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        # Each piece ends at a hyphen, except possibly a final hyphen-free piece.
        # The pieces cover every character of the word exactly once.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy line packing. `used` is the length of the current line's content.
    lines = []
    current = []
    used = 0
    for tok in tokens:
        if not current:
            current = [tok]
            used = len(tok)
        elif used + 1 + len(tok) <= width:
            current.append(tok)
            used += 1 + len(tok)
        else:
            lines.append(" ".join(current))
            current = [tok]
            used = len(tok)
    if current:
        lines.append(" ".join(current))

    return "\n".join(lines)