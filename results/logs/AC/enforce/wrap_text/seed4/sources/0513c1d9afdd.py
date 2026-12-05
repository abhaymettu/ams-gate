def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters. Words are separated by single
    spaces within a line and by newlines between lines.

    A word longer than `width` is split into pieces: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same word are joined with no separator, so a line break between them is a
    break inside the word, not between words.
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
        # Every piece is non-empty and at most `width` characters long.
        if len(word) <= width:
            return [word]
        out = []
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Together they cover every character of the word exactly once.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                out.append(piece)
            else:
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    lines = []
    current = ""
    for word in text.split():
        for i, piece in enumerate(pieces_of(word)):
            if not current:
                current = piece
                continue
            # The first piece of a word follows a space. Later pieces of the
            # same word continue it directly with no separator.
            sep = " " if i == 0 else ""
            if len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)

    return "\n".join(lines)