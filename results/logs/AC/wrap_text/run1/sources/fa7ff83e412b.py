def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, separated by single
    spaces within a line and newlines between lines.

    A word of at most ``width`` characters is kept whole. A longer word is
    first broken at its existing hyphens (each hyphen stays at the end of its
    piece). Each such piece then packs as a separate token, so pieces may share
    a line separated by a space. A piece still longer than ``width`` is
    hard-split every ``width`` characters; those chunks are joined directly
    with no space.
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
        # Hyphen-delimited segments; each hyphen stays at the end of its segment.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split segments that are still too long. Only the first chunk
            # of a segment is separated by a space; later chunks are joined to it.
            for i, start in enumerate(range(0, len(segment), width)):
                tokens.append((segment[start:start + width], i == 0))

    # Greedy line packing.
    lines = []
    current = ""
    for piece, space_before in tokens:
        if not current:
            current = piece
        elif len(current) + (1 if space_before else 0) + len(piece) <= width:
            current += (" " if space_before else "") + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)