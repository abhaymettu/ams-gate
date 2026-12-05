import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Pieces of the same word are joined without a space.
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

    # Each token is (chunk, starts_word). Every chunk is non-empty and at most
    # `width` characters. starts_word is False for chunks that continue the
    # previous chunk of the same word, so no space may be inserted before them.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, True))
            continue
        first = True
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                tokens.append((piece[start:start + width], first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, starts_word in tokens:
        if not current:
            current = chunk
            continue
        sep = " " if starts_word else ""
        if len(current) + len(sep) + len(chunk) <= width:
            current += sep + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)