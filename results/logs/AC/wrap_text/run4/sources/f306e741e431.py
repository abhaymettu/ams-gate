def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces and newlines between lines.

    A word longer than `width` is first broken at hyphens: each hyphen is a
    legal break point and the hyphen is kept at the end of its piece. Any
    piece still longer than `width` is hard-split every `width` characters.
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

    # Build the sequence of tokens to pack greedily.
    tokens = []
    for word in text.split():  # str.split() collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue

        # Hyphens are preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy packing: place tokens on the current line while they fit,
    # tracking the line length so each line is joined only once.
    lines = []
    line = []
    line_len = 0
    for tok in tokens:
        if not line:
            line = [tok]
            line_len = len(tok)
        elif line_len + 1 + len(tok) <= width:
            line.append(tok)
            line_len += 1 + len(tok)
        else:
            lines.append(" ".join(line))
            line = [tok]
            line_len = len(tok)
    if line:
        lines.append(" ".join(line))

    return "\n".join(lines)