import re

# Splits a word into hyphen-terminated pieces, keeping each hyphen at the end
# of its piece. Covers every character, e.g. "a--b" -> ["a-", "-", "b"].
_HYPHEN_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters.
    """
    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the sequence of tokens to pack. str.split() collapses all
    # whitespace runs and yields no empty words.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Hyphens are the preferred break points; every piece is non-empty.
        for piece in _HYPHEN_PIECE_RE.findall(word):
            # Pieces that still exceed the width are hard-split. A piece that
            # already fits yields a single chunk, so this covers both cases.
            for i in range(0, len(piece), width):
                tokens.append(piece[i:i + width])

    # Greedy packing: join tokens with single spaces while they fit.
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