import re

_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def _split_long_word(word, width):
    """Break a word longer than `width` into tokens no longer than `width`.

    Existing hyphens are break points first: each piece keeps its trailing
    hyphen. Any piece still longer than `width` is hard-split every `width`
    characters.
    """
    tokens = []
    for piece in _PIECE_RE.findall(word):
        if len(piece) <= width:
            tokens.append(piece)
        else:
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])
    return tokens


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between tokens on a line and newlines between lines. A word longer than
    `width` is split by _split_long_word, so its pieces become separate
    tokens and may be joined by a space when they share a line.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
        else:
            tokens.extend(_split_long_word(word, width))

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