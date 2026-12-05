def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Pieces of the same word that share a line are joined with no space.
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

    # Each unit is (fragment, continues_word).
    #   continues_word=False: fragment begins a new word; it is separated
    #                         from the preceding text by a single space.
    #   continues_word=True:  fragment is the next piece of the same word;
    #                         it is joined to the preceding text with no space.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, False))
            continue
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        pieces = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))
        for k, frag in enumerate(pieces):
            units.append((frag, k > 0))

    # Greedy line packing. Every fragment has length <= width.
    lines = []
    current = ""
    for frag, continues in units:
        if not current:
            current = frag
            continue
        sep = "" if continues else " "
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)