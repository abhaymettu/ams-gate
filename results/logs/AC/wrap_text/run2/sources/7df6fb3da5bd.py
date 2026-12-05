import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is split into fragments. Existing hyphens are
    preferred break points (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined without a space when they share a
    line.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each fragment is (chunk, glued). glued=True means the chunk continues
    # the previous fragment of the same word and must be joined with no space.
    fragments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            fragments.append((word, False))
            continue
        first = True
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Hard-split pieces that are still too long.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                fragments.append((chunk, not first))
                first = False

    # Greedy packing: a new word gets a space before it on the same line,
    # a glued continuation is appended directly.
    lines = []
    current = ""
    for frag, glued in fragments:
        if not current:
            current = frag
        elif glued:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        else:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)