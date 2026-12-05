def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, with single spaces
    between tokens on a line and newlines between lines.

    A word longer than ``width`` is first broken at its existing hyphens. Each
    hyphen-delimited piece (the hyphen stays at the end of its piece) becomes
    its own token, so pieces may share a line separated by a space. Any piece
    still longer than ``width`` is hard-split every ``width`` characters; the
    chunks of one piece are contiguous and are glued together.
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

    # Each token is (chunk, space_before). space_before is True for anything
    # that starts a new word or a new hyphen piece; False only for a hard-split
    # continuation chunk, which is directly contiguous with the previous chunk.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Hyphen pieces: "state-", "of-", ..., with the hyphen kept at the end.
        # A trailing piece without a hyphen is matched by the second alternative.
        pieces = re.findall(r"[^-]*-|[^-]+", word)
        for piece in pieces:
            for start in range(0, len(piece), width):
                chunk = piece[start:start + width]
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