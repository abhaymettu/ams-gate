def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters. Fragments of the same split word are
    joined with no space between them.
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

    # Each token is (fragment, glue). glue=True means the fragment continues
    # the previous fragment of the same word, so no space goes between them.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        first_piece = True
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                tokens.append((piece, not first_piece))
            else:
                # Still too long: hard-split every `width` characters.
                for i in range(0, len(piece), width):
                    chunk = piece[i:i + width]
                    tokens.append((chunk, (not first_piece) or i > 0))
            first_piece = False

    # Greedy packing. Every token is at most `width` long, so no line can
    # exceed `width`.
    lines = []
    current = ""
    for frag, glue in tokens:
        if not current:
            current = frag
        elif glue and len(current) + len(frag) <= width:
            current += frag
        elif not glue and len(current) + 1 + len(frag) <= width:
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)