import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments of the same original word are joined with
    no space; separate words are joined with one space.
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

    # Each segment is (fragment, glue). glue=True means the fragment continues
    # the previous fragment of the same original word, so no space goes between them.
    segments = []
    for word in text.split():
        if len(word) <= width:
            segments.append((word, False))
            continue
        first = True
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long (short pieces yield one chunk).
            for start in range(0, len(piece), width):
                chunk = piece[start:start + width]
                segments.append((chunk, not first))
                first = False

    # Greedy line packing.
    lines = []
    current = None
    for fragment, glue in segments:
        if current is None:
            current = fragment
        elif len(current) + (0 if glue else 1) + len(fragment) <= width:
            current += fragment if glue else " " + fragment
        else:
            lines.append(current)
            current = fragment
    if current is not None:
        lines.append(current)

    return "\n".join(lines)