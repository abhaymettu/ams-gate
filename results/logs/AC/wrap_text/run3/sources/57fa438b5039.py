def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece). Any piece still longer than width is hard-split
    every `width` characters. Fragments of the same word are glued back together
    without a space when they share a line; fragments of different words are
    separated by a single space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (fragment, glue). glue=True means the fragment continues the
    # previous fragment of the same word and must be joined with no space.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # Every character belongs to exactly one piece, so no text is lost.
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                subs = [piece]
            else:
                subs = [piece[i:i + width] for i in range(0, len(piece), width)]
            for sub in subs:
                tokens.append((sub, not first))
                first = False

    lines = []
    current = ""
    for frag, glue in tokens:
        if not current:
            current = frag
        elif glue:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        else:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)