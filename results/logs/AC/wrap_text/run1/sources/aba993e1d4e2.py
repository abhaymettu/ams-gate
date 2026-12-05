def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between pieces on a line and newlines between lines.

    A word longer than ``width`` is first broken at its existing hyphens; each
    hyphen stays at the end of its piece. Each such piece is a separate token,
    so pieces from the same word may share a line separated by a space. Any
    piece still longer than ``width`` is hard-split into chunks of ``width``
    characters; the chunks of one piece are joined directly.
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
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # Every segment is non-empty, so range() below yields at least one chunk.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split segments that are still too long. Only the first chunk
            # of a segment is preceded by a space; the rest join it directly.
            for i, start in enumerate(range(0, len(segment), width)):
                tokens.append((segment[start:start + width], i == 0))

    # Greedy line packing.
    lines = []
    current = ""
    for piece, space_before in tokens:
        if current:
            gap = " " if space_before else ""
            if len(current) + len(gap) + len(piece) <= width:
                current += gap + piece
                continue
            lines.append(current)
        current = piece
    lines.append(current)

    return "\n".join(lines)