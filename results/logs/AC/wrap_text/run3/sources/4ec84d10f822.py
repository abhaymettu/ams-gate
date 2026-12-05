def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters. Fragments of the same word are glued together
    (no space inserted between them) when they share a line.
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

    # Each token is (fragment, glued). glued=True means the fragment continues
    # the previous fragment of the same word, so no space goes between them.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                frags = [piece]
            else:
                frags = [piece[i:i + width] for i in range(0, len(piece), width)]
            for frag in frags:
                tokens.append((frag, not first))
                first = False

    lines = []
    current = ""
    for frag, glued in tokens:
        if not current:
            current = frag
        elif glued:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        elif len(current) + 1 + len(frag) <= width:
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)