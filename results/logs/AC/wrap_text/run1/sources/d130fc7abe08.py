def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    inside a line and newlines between lines.

    A word longer than ``width`` is split first at its existing hyphens (each
    hyphen stays at the end of its piece). Each such piece then becomes a
    separate packing unit, separated from its neighbours by a space when they
    share a line. Any piece still longer than ``width`` is hard-split every
    ``width`` characters; the continuation chunks are joined directly to the
    chunk before them with no space.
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

    # Each token is (piece, space_before).
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Split at hyphens, keeping each hyphen at the end of its segment.
        # Every segment is a new packing unit, so it gets a leading space.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split segments that are still too long. Only the first
            # chunk of a segment is separated by a space; continuation chunks
            # are joined directly to the chunk before them.
            for index, start in enumerate(range(0, len(segment), width)):
                chunk = segment[start:start + width]
                tokens.append((chunk, index == 0))

    # Greedy line packing.
    lines = []
    current = None
    for piece, space_before in tokens:
        if current is None:
            current = piece
        elif len(current) + (1 if space_before else 0) + len(piece) <= width:
            current += (" " if space_before else "") + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)