def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word no longer than ``width`` is kept whole. A longer word is first
    broken at its existing hyphens (each hyphen stays at the end of its piece);
    each hyphen-delimited piece becomes its own token, separated from its
    neighbours by a space when they share a line. Any piece still longer than
    ``width`` is hard-split every ``width`` characters; the chunks of a single
    hard-split piece are joined without a space.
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

    # Each token is (piece, space_before). space_before is True for the start
    # of a word and for the start of every hyphen-delimited segment. It is False
    # only for the continuation chunks of a segment that was hard-split.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Each segment ends with its hyphen (except possibly the last one).
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, start == 0))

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