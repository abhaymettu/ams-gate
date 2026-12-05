import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments of one split word are joined with no space;
    separate words are joined with a single space.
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

    # Each unit is (fragment, starts_word). Every fragment is non-empty and at
    # most `width` characters. Only the first fragment of a word has
    # starts_word=True; later fragments of the same word continue it with no space.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, True))
            continue
        first = True
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long (short pieces yield one chunk).
            for start in range(0, len(piece), width):
                units.append((piece[start:start + width], first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for frag, starts_word in units:
        if not current:
            current = frag
        else:
            sep = " " if starts_word else ""
            if len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)