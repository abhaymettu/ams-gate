import re

_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Chunks from the same word are joined with no space;
    different words are joined with a single space.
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

    # Each unit is (chunk, glue). `glue` is the separator placed before the
    # chunk when it follows another chunk on the same line: " " before the
    # first chunk of a word, "" before a continuation chunk of the same word.
    # Every chunk is non-empty and at most `width` characters.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, " "))
            continue
        first = True
        for piece in _PIECE_RE.findall(word):
            for start in range(0, len(piece), width):
                chunk = piece[start:start + width]
                units.append((chunk, " " if first else ""))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, glue in units:
        if not current:
            current = chunk
        elif len(current) + len(glue) + len(chunk) <= width:
            current += glue + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)