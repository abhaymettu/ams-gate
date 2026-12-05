def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than ``width`` is first broken at its existing hyphens; each
    hyphen-terminated segment becomes its own piece (the hyphen stays at the
    end of the piece). Any piece still longer than ``width`` is hard-split
    every ``width`` characters.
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
    # Every new word or hyphen-segment starts after a space; hard-split
    # continuation chunks attach directly to the chunk before them.
    tokens = []
    for word in words:
        if len(word) <= width:
            tokens.append((word, True))
            continue
        # Segments end at each hyphen (hyphen included) or at the end of the word.
        segments = re.findall(r"[^-]*-|[^-]+", word)
        for segment in segments:
            for start in range(0, len(segment), width):
                chunk = segment[start:start + width]
                tokens.append((chunk, start == 0))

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
    if current is not None:
        lines.append(current)

    return "\n".join(lines)