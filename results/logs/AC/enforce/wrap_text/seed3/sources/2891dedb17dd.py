import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments from the same word are joined without a
    space; separate words are joined with a single space.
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

    lines = []
    current = ""
    for word in text.split():
        # Each word becomes a list of fragments, each at most `width` characters.
        if len(word) <= width:
            fragments = [word]
        else:
            fragments = []
            for piece in re.findall(r"[^-]*-|[^-]+", word):
                for start in range(0, len(piece), width):
                    fragments.append(piece[start:start + width])

        for i, frag in enumerate(fragments):
            # Only the first fragment of a word is preceded by a space.
            # Later fragments of the same word are glued to the previous one.
            sep = " " if i == 0 else ""
            if current and len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                if current:
                    lines.append(current)
                current = frag

    if current:
        lines.append(current)

    return "\n".join(lines)