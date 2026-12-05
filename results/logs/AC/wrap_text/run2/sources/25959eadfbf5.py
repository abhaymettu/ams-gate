import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line. A word longer than `width` is broken first
    after existing hyphens (the hyphen stays on its piece), and any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same word are joined with no space, and a line break is used only when a
    piece does not fit.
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

    # Each segment is (chunk, starts_word). A chunk with starts_word=False
    # continues the previous chunk's word and is joined to it without a space.
    segments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            segments.append((word, True))
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Hard-split pieces that are still too long.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                segments.append((chunk, first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for chunk, starts_word in segments:
        if not current:
            current = chunk
        elif starts_word:
            if len(current) + 1 + len(chunk) <= width:
                current += " " + chunk
            else:
                lines.append(current)
                current = chunk
        elif len(current) + len(chunk) <= width:
            current += chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)
    return "\n".join(lines)