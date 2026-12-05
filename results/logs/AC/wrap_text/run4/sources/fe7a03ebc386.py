def _split_long_word(word, width):
    """Break a word longer than `width` into pieces that each fit in `width`.

    Hyphens are preferred break points; each piece keeps its trailing hyphen.
    Any piece still longer than `width` is hard-split every `width` characters.
    """
    parts = word.split("-")
    pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]

    out = []
    for piece in pieces:
        if not piece:
            continue
        if len(piece) <= width:
            out.append(piece)
        else:
            out.extend(piece[i:i + width] for i in range(0, len(piece), width))
    return out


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

    # str.split() with no arguments collapses all whitespace runs.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
        else:
            tokens.extend(_split_long_word(word, width))

    # Greedy packing: add tokens to the current line while they fit.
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