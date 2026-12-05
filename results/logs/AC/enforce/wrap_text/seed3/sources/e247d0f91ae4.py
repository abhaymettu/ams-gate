import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is split into pieces: first at existing hyphens
    (each hyphen stays at the end of its piece), then any piece still longer
    than `width` is hard-split every `width` characters. Pieces of the same
    word are joined directly, without a space, whether they share a line or
    not.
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

    # Each unit is (piece, glued). A glued piece continues the previous piece's
    # word, so it is joined to it with no space. Every piece is non-empty and
    # at most `width` characters long.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, False))
            continue
        first = True
        # Each hyphen piece keeps its trailing hyphen; the regex never matches
        # an empty string, so every piece is non-empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(piece), width):
                units.append((piece[start:start + width], not first))
                first = False

    # Greedy packing. `current` always ends with the most recently placed
    # piece, so a glued piece can be appended to it directly.
    lines = []
    current = ""
    for piece, glued in units:
        if not current:
            current = piece
            continue
        sep = "" if glued else " "
        if len(current) + len(sep) + len(piece) <= width:
            current += sep + piece
        else:
            lines.append(current)
            current = piece
    if current:
        lines.append(current)

    return "\n".join(lines)