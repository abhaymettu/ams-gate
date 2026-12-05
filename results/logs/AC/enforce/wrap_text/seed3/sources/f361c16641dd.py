import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Pieces of a split word that land on the same line are
    joined directly, with no space between them.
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

    # Each token is (chunk, glued). glued=True means the chunk continues the
    # previous chunk of the same word, so it joins with no space on a line.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(piece), width):
                tokens.append((piece[start:start + width], not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, glued in tokens:
        if not current:
            current = chunk
        elif glued:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
        elif len(current) + 1 + len(chunk) <= width:
            current += " " + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)