def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily,
    with single spaces between words and newlines between lines.

    A word longer than width is split into fragments that are glued back
    together with no separator when packed:
      1. Break after every hyphen, keeping the hyphen at the end of its piece.
      2. Any piece still longer than width is hard-split every `width` characters.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    import re

    # Each chunk is (text, glued). glued=True means the chunk continues the
    # previous chunk of the same word and must be joined to it with no space.
    chunks = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            chunks.append((word, False))
            continue
        pieces = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))
        for k, p in enumerate(pieces):
            chunks.append((p, k > 0))

    lines = []
    current = None
    for chunk, glued in chunks:
        if current is None:
            current = chunk
        elif glued:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
        else:
            if len(current) + 1 + len(chunk) <= width:
                current += " " + chunk
            else:
                lines.append(current)
                current = chunk
    if current is not None:
        lines.append(current)
    return "\n".join(lines)