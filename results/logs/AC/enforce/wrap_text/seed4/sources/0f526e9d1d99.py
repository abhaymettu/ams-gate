def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters. Words are separated by single
    spaces within a line and lines are separated by newlines. A word longer than
    `width` is first split after each existing hyphen (the hyphen stays at the
    end of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Fragments of one split word are joined with no space
    between them; only distinct words are separated by a space.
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

    lines = []
    current = ""
    for word in text.split():
        # Fragments of one word. Each fragment has length <= width and
        # fragments are joined without a separator; distinct words are joined
        # with a single space.
        if len(word) <= width:
            fragments = [word]
        else:
            fragments = []
            # Hyphen-terminated pieces, plus a trailing hyphen-free remainder.
            # Every character belongs to exactly one piece and no piece is empty.
            for piece in re.findall(r"[^-]*-|[^-]+", word):
                if len(piece) <= width:
                    fragments.append(piece)
                else:
                    fragments.extend(
                        piece[i:i + width] for i in range(0, len(piece), width)
                    )

        for k, frag in enumerate(fragments):
            if not current:
                current = frag
            elif k == 0:
                # Start of a new word: separate from the previous word by a space.
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                else:
                    lines.append(current)
                    current = frag
            elif len(current) + len(frag) <= width:
                # Continuation of a split word: no separator.
                current += frag
            else:
                lines.append(current)
                current = frag

    if current:
        lines.append(current)

    return "\n".join(lines)