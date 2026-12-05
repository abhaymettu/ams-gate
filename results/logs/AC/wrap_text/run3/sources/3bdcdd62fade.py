def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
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

    import re

    # Hyphen-delimited pieces: each piece ends with its hyphen when one exists.
    # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
    piece_pattern = re.compile(r"[^-]*-|[^-]+")

    tokens = []
    for word in text.split():  # collapses every whitespace run, drops empties
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in piece_pattern.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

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