import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Pieces of one word are joined without a space; words
    are separated by a single space.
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

    # Each token is (chunk, joined). joined=True means the chunk continues the
    # previous chunk of the same word, so no space goes between them.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Pieces are never empty, so this yields at least one chunk.
            for start in range(0, len(piece), width):
                tokens.append((piece[start:start + width], not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, joined in tokens:
        sep = "" if joined else " "
        if current and len(current) + len(sep) + len(chunk) <= width:
            current += sep + chunk
        else:
            if current:
                lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)