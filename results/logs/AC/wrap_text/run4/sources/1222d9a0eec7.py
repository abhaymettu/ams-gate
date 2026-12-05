def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. Lines are separated by newline characters.

    A word longer than `width` is first broken at hyphens (each piece keeps
    its trailing hyphen). Any piece still longer than `width` is hard-split
    every `width` characters.
    """
    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def pieces_for(word):
        """Return the tokens a single whitespace-free word contributes."""
        if len(word) <= width:
            return [word]

        # Existing hyphens are the preferred break points; each piece keeps
        # its trailing hyphen. The final piece has no trailing hyphen and is
        # dropped if empty (word ended in "-").
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])

        out = []
        for piece in pieces:
            if len(piece) <= width:
                out.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    # str.split() with no arguments collapses all whitespace runs.
    tokens = [tok for word in text.split() for tok in pieces_for(word)]

    # Greedy packing: join tokens with single spaces while they fit.
    lines = []
    current = []
    current_len = 0
    for tok in tokens:
        if not current:
            current = [tok]
            current_len = len(tok)
        elif current_len + 1 + len(tok) <= width:
            current.append(tok)
            current_len += 1 + len(tok)
        else:
            lines.append(" ".join(current))
            current = [tok]
            current_len = len(tok)
    if current:
        lines.append(" ".join(current))

    return "\n".join(lines)