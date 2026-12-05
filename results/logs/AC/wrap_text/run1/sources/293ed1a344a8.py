def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. Words are separated
    by single spaces within a line, and lines are separated by newlines.

    A word longer than ``width`` is split into pieces at its existing hyphens
    (each hyphen stays at the end of its piece). Any piece still longer than
    ``width`` is hard-split every ``width`` characters. Every piece is then
    packed exactly like a word, so pieces from the same original word that
    land on the same line are separated by a space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the list of pieces to pack. Every piece is non-empty.
    pieces = []
    for word in text.split():
        if len(word) <= width:
            pieces.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # The pattern covers every character of the word exactly once.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                pieces.append(segment[start:start + width])

    if not pieces:
        return ""

    # Greedy line packing: every piece is separated from the previous one by a
    # single space if they share a line, and a new line starts otherwise.
    lines = []
    current = ""
    for piece in pieces:
        if not current:
            current = piece
        elif len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)