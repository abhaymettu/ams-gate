def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than ``width`` is broken first at its existing hyphens. Each
    hyphen-terminated segment becomes its own token (separated by a space from
    the previous token, as in the expected outputs), and the hyphen stays at
    the end of its piece. Any segment still longer than ``width`` is hard-split
    every ``width`` characters; continuation chunks of the same segment are
    joined directly with no space.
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
        # Each segment ends with its hyphen (if any); the regex consumes the
        # whole word because every character is matched by one alternative.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            # Every segment starts a new token with a space before it. Only
            # the first chunk of a hard-split segment gets the space; the
            # continuation chunks are joined to it directly.
            for i, start in enumerate(range(0, len(segment), width)):
                chunk = segment[start:start + width]
                tokens.append((chunk, i == 0))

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