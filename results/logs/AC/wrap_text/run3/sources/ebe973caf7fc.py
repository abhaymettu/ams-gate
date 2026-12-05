def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than width is split: it is broken after each hyphen (the hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every `width` characters. Pieces of the same word are joined with
    no space between them; a space is used only between different words.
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

    # Each token is (piece, glued). glued=True means the piece continues the
    # previous piece of the same source word, so it is joined with no space.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue
        first = True
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                tokens.append((chunk, not first))
                first = False

    lines = []
    current = ""
    for piece, glued in tokens:
        if not current:
            current = piece
        elif glued:
            if len(current) + len(piece) <= width:
                current += piece
            else:
                lines.append(current)
                current = piece
        else:
            if len(current) + 1 + len(piece) <= width:
                current += " " + piece
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return "\n".join(lines)