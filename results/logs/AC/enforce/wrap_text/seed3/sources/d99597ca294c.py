import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken at existing hyphens (each hyphen
    stays at the end of its piece). Any piece still longer than `width` is
    hard-split every `width` characters. The chunks of one split word are glued
    together, so they are joined with no space between them.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple of (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each token is (chunk, glued). A glued chunk continues the previous
    # chunk's word and must be joined to it with no separator.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        chunks = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                chunks.append(piece[start:start + width])

        tokens.append((chunks[0], False))
        tokens.extend((chunk, True) for chunk in chunks[1:])

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, glued in tokens:
        if not current:
            current = chunk
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(chunk) <= width:
            current += sep + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)