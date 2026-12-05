def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece). Any piece still longer than width is hard-split
    every `width` characters.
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

    # Tokenize: str.split() with no arguments collapses all whitespace runs.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue

        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"; "-" -> "-"
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])

        for piece in pieces:
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Hard-split any piece that still does not fit.
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    # Greedy packing. Every token is non-empty and at most `width` characters.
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