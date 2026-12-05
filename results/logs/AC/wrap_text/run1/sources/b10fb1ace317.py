def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is split into hyphen-terminated segments (each hyphen stays at
    the end of its piece). Segments that are still longer than ``width`` are
    hard-split every ``width`` characters. Pieces from different words or
    segments are separated by a single space when they share a line; hard-split
    chunks of the same segment are joined directly.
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

    words = text.split()
    if not words:
        return ""

    # Each token is (piece, spaced). spaced is True when the piece starts a new
    # word or a new hyphen segment, so it is separated from its predecessor by
    # a space if both land on the same line. A hard-split continuation chunk
    # (start > 0) is glued directly to the chunk before it.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Each segment keeps its trailing hyphen; the findall covers every character.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, start == 0))

    # Greedy line packing.
    lines = []
    current = None
    for piece, spaced in tokens:
        if current is None:
            current = piece
        elif len(current) + (1 if spaced else 0) + len(piece) <= width:
            current += (" " if spaced else "") + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)