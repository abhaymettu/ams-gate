import re


_HYPHEN_PIECE = re.compile(r"[^-]*-|[^-]+")


def _hard_split(piece, width):
    """Split piece into chunks of at most width characters."""
    return [piece[i:i + width] for i in range(0, len(piece), width)]


def _tokens_for_word(word, width):
    """Return the unbreakable tokens for one whitespace-free word."""
    if len(word) <= width:
        return [word]
    tokens = []
    # Hyphens are the preferred break points; each piece keeps its trailing hyphen.
    for piece in _HYPHEN_PIECE.findall(word):
        if len(piece) <= width:
            tokens.append(piece)
        else:
            tokens.extend(_hard_split(piece, width))
    return tokens


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines. A word longer than
    `width` is first broken after existing hyphens (the hyphen stays on the
    piece), and any piece still longer than `width` is hard-split every
    `width` characters.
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

    # str.split() with no arguments collapses all runs of whitespace.
    tokens = []
    for word in text.split():
        tokens.extend(_tokens_for_word(word, width))

    # Greedy packing: single spaces within a line, newlines between lines.
    lines = []
    current = None
    for tok in tokens:
        if not tok:
            continue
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