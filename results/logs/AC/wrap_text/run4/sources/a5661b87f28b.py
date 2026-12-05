def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line. A word longer than `width` is first broken at
    hyphens (each piece keeps its trailing hyphen). Any piece still longer than
    `width` is hard-split every `width` characters. Pieces of the same word are
    joined with no space between them, so a line break inside a word never
    introduces a space that was not in the input.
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

    # Each token is (fragment, glued). glued=True means the fragment continues
    # the previous fragment of the same word, so no space is placed between them.
    tokens = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        first_of_word = True
        for piece in pieces:
            if not piece:
                continue
            # Pieces still longer than width are hard-split every `width` characters.
            for i in range(0, len(piece), width):
                tokens.append((piece[i:i + width], not first_of_word))
                first_of_word = False

    # Greedy packing.
    lines = []
    current = None
    for frag, glued in tokens:
        if current is None:
            current = frag
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current is not None:
        lines.append(current)

    return "\n".join(lines)