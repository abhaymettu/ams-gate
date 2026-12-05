import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken at existing hyphens (each hyphen
    stays at the end of its piece). Any piece still longer than `width` is
    hard-split every `width` characters. Fragments of the same word are joined
    without a space, whether they share a line or not.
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

    # Each item is (fragment, glued). A fragment is non-empty and at most
    # `width` characters. glued=True means the fragment continues the previous
    # fragment of the same word, so it is joined with no space.
    items = []
    for word in text.split():
        if len(word) <= width:
            items.append((word, False))
            continue
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(piece), width):
                items.append((piece[start:start + width], not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for frag, glued in items:
        if not current:
            current = frag
        elif glued and len(current) + len(frag) <= width:
            current += frag
        elif not glued and len(current) + 1 + len(frag) <= width:
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)