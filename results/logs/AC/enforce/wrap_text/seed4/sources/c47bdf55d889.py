def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is split into
    pieces: first after each existing hyphen (the hyphen stays at the end of its
    piece), then any piece still longer than `width` is hard-split every `width`
    characters. Pieces of the same word are joined with no separator, so a split
    word is never given a spurious space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each entry is one word as a list of pieces; every piece has length <= width.
    words = []
    for word in text.split():
        if len(word) <= width:
            words.append([word])
            continue
        pieces = []
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))
        words.append(pieces)

    # Greedy line packing.
    lines = []
    current = ""
    for pieces in words:
        for k, piece in enumerate(pieces):
            if not current:
                current = piece
            elif k == 0:
                # First piece of a word: separated from the previous word by a space.
                if len(current) + 1 + len(piece) <= width:
                    current += " " + piece
                else:
                    lines.append(current)
                    current = piece
            else:
                # Continuation piece of the same word: no separator.
                if len(current) + len(piece) <= width:
                    current += piece
                else:
                    lines.append(current)
                    current = piece
    if current:
        lines.append(current)

    return "\n".join(lines)