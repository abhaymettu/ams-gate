def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the stream of tokens to pack. Every token is non-empty and fits in `width`.
    tokens = []
    for word in text.split():  # str.split() also collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        # Hyphen-terminated pieces ("a-", "-", "b-"), plus a trailing hyphen-free
        # remainder if any. Every character lands in exactly one non-empty piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    # Greedy line packing. None marks "no line in progress"; tokens are never empty,
    # so the sentinel is unambiguous.
    lines = []
    current = None
    for tok in tokens:
        if current is None:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current is not None:
        lines.append(current)

    return "\n".join(lines)