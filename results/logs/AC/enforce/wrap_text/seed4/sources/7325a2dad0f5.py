def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Pieces of the same word are joined without a space; a space separates words.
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

    # Build fragments as (piece, starts_word). Every piece is non-empty and
    # at most `width` characters. Only the first fragment of a word starts a word.
    fragments = []
    for word in text.split():
        if len(word) <= width:
            fragments.append((word, True))
            continue
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                fragments.append((piece[i:i + width], first))
                first = False

    # Greedy line packing.
    lines = []
    current = ""
    for frag, starts_word in fragments:
        if not current:
            current = frag
        elif starts_word:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
        else:
            # Continuation of a split word: no separating space.
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)