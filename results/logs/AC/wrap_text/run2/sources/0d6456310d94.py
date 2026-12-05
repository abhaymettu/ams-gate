def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines. A word longer than `width` is
    first broken after existing hyphens (the hyphen stays on the piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Pieces of the same word that share a line are joined with no space.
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

    # Build tokens as (piece, glued). glued=True means the piece continues the
    # previous piece of the same word and must be joined with no space.
    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Break after each hyphen, keeping the hyphen at the end of its piece.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        is_first = True
        for piece in pieces:
            if len(piece) <= width:
                subs = [piece]
            else:
                # Hard-split pieces that are still too long.
                subs = [piece[i:i + width] for i in range(0, len(piece), width)]
            for sub in subs:
                tokens.append((sub, not is_first))
                is_first = False

    # Greedy packing: single spaces between words, no space between glued
    # pieces, newlines between lines.
    lines = []
    current = ""
    for tok, glued in tokens:
        if not current:
            current = tok
        elif glued:
            if len(current) + len(tok) <= width:
                current += tok
            else:
                lines.append(current)
                current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)
    return "\n".join(lines)