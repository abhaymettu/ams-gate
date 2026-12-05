def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily,
    separated by single spaces within a line and newlines between lines.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters.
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

    # Collapse all whitespace runs by splitting on whitespace.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece still too long; short pieces become one chunk.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join tokens with a single space while the line fits.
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