import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken at existing hyphens (each
    hyphen stays at the end of its piece). Any piece still longer than
    `width` is hard-split every `width` characters.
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

    piece_re = re.compile(r"[^-]*-|[^-]+")

    # Build tokens. Each token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # The regex covers every character of the word, so no text is lost.
        for piece in piece_re.findall(word):
            for start in range(0, len(piece), width):
                tokens.append(piece[start:start + width])

    # Greedy line packing. `used` is the length of the current line's text.
    lines = []
    current = []
    used = 0
    for token in tokens:
        if not current:
            current = [token]
            used = len(token)
        elif used + 1 + len(token) <= width:
            current.append(token)
            used += 1 + len(token)
        else:
            lines.append(" ".join(current))
            current = [token]
            used = len(token)
    if current:
        lines.append(" ".join(current))

    return "\n".join(lines)