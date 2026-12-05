def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, and the words are
    packed greedily into lines of at most ``width`` characters, with single
    spaces between pieces on a line and newlines between lines.

    A word longer than ``width`` is first broken at its existing hyphens, with
    each hyphen kept at the end of its piece. Any piece still longer than
    ``width`` is hard-split every ``width`` characters. Every resulting piece
    is then treated as an ordinary token for packing.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the token list: whole words that fit, otherwise their pieces.
    pieces = []
    for word in text.split():
        if len(word) <= width:
            pieces.append(word)
            continue
        # Hyphen-terminated segments; every character belongs to exactly one.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    if not pieces:
        return ""

    # Greedy line packing. Every piece is non-empty and at most ``width``
    # long, and a line only grows while it stays within ``width``.
    lines = []
    current = pieces[0]
    for piece in pieces[1:]:
        if len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)