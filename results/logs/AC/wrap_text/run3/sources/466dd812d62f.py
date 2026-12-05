def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily,
    with single spaces inside a line and newlines between lines.

    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece). Any piece still longer than width is hard-split
    every `width` characters.
    """
    import re

    # Validate input.
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build tokens. Every token is non-empty and at most `width` characters,
    # so any single token always fits on an empty line.
    tokens = []
    for word in text.split():  # str.split() collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(
                    piece[i:i + width] for i in range(0, len(piece), width)
                )

    # Greedy packing.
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