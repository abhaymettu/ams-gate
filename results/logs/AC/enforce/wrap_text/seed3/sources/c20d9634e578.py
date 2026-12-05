import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments of one split word are joined with no space
    when they share a line; only separate words get a single space.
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

    # Each token is (fragment, glue). glue=True means the fragment continues
    # the previous fragment of the same word, so it joins with no space.
    # Every fragment is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append((word, False))
            continue
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        fragments = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                fragments.append(piece[start:start + width])
        for i, fragment in enumerate(fragments):
            tokens.append((fragment, i > 0))

    # Greedy line packing.
    lines = []
    current = ""
    for fragment, glue in tokens:
        if not current:
            current = fragment
        elif glue:
            if len(current) + len(fragment) <= width:
                current += fragment
            else:
                lines.append(current)
                current = fragment
        else:
            if len(current) + 1 + len(fragment) <= width:
                current += " " + fragment
            else:
                lines.append(current)
                current = fragment
    if current:
        lines.append(current)

    return "\n".join(lines)