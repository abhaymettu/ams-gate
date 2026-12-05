def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is split after
    each existing hyphen (the hyphen stays at the end of its piece); any piece
    still longer than `width` is hard-split every `width` characters. Pieces of
    the same word are joined without a space, so a split word is only ever
    broken at a hyphen or inside a hard split, never with an inserted space.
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

    # Build units as (chunk, starts_word). A chunk with starts_word=False continues
    # the previous chunk's word and must be joined to it without a space.
    # Every chunk is non-empty and at most `width` characters long.
    units = []
    for word in text.split():
        if len(word) <= width:
            units.append((word, True))
            continue
        first = True
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                units.append((piece, first))
                first = False
            else:
                for i in range(0, len(piece), width):
                    units.append((piece[i:i + width], first))
                    first = False

    # Greedy line packing.
    lines = []
    current = ""
    for chunk, starts_word in units:
        if not current:
            current = chunk
        elif starts_word:
            if len(current) + 1 + len(chunk) <= width:
                current += " " + chunk
            else:
                lines.append(current)
                current = chunk
        else:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)