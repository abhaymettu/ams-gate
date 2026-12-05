def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is broken first after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters. Fragments of the same word are joined with no
    space when they share a line; separate words are joined with one space.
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

    # Each token is (fragment, glued). A glued fragment continues the previous
    # fragment of the same word, so it is joined to it with no space.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue
        pieces = []
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))
        for k, piece in enumerate(pieces):
            tokens.append((piece, k > 0))

    lines = []
    current = ""
    for frag, glued in tokens:
        if not current:
            current = frag
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)