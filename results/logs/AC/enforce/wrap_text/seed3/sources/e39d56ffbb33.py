import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments of the same word are joined without a space,
    so a split word is only ever broken, never altered.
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

    # Each token is (fragment, glued). glued=True means the fragment continues
    # the previous fragment of the same word, so no space is placed between them.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                tokens.append((piece[start:start + width], not first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for fragment, glued in tokens:
        if not current:
            current = fragment
        elif glued:
            # Continuation of the same word: join directly, or break here.
            if len(current) + len(fragment) <= width:
                current += fragment
            else:
                lines.append(current)
                current = fragment
        elif len(current) + 1 + len(fragment) <= width:
            current += " " + fragment
        else:
            lines.append(current)
            current = fragment
    if current:
        lines.append(current)

    return "\n".join(lines)