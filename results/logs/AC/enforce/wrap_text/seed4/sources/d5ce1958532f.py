def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters. Words are separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is split into pieces: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same word are joined without a space when they share a line, since they
    were one word originally; they are only separated by a line break.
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

    def pieces_of(word):
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        out = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                out.append(piece)
            else:
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    lines = []
    current = ""

    def place(piece, sep):
        # Append `piece` to the current line with `sep` before it if it fits;
        # otherwise start a new line with it. Every piece is at most `width`.
        nonlocal current
        if current and len(current) + len(sep) + len(piece) <= width:
            current += sep + piece
        else:
            if current:
                lines.append(current)
            current = piece

    for word in text.split():
        if len(word) <= width:
            place(word, " ")
        else:
            # The first piece starts a new word, so it is space-separated.
            # Later pieces continue the same word, so they are joined directly.
            for i, piece in enumerate(pieces_of(word)):
                place(piece, " " if i == 0 else "")

    if current:
        lines.append(current)

    return "\n".join(lines)