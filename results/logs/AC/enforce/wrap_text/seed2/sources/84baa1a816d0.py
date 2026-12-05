def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Pieces of one long word are joined
    without a space, since they are fragments of the same word.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def pieces_of(word):
        # Break a too-long word after its hyphens, then hard-split any
        # piece that is still longer than width. Every piece is <= width.
        out = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                out.append(piece[i:i + width])
        return out

    lines = []
    current = ""
    for word in text.split():
        if len(word) <= width:
            # Ordinary word: separated from the previous word by one space.
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                lines.append(current)
                current = word
            continue

        pieces = pieces_of(word)
        # The first piece starts a new word, so it takes a space separator.
        first = pieces[0]
        if current and len(current) + 1 + len(first) <= width:
            current += " " + first
        else:
            if current:
                lines.append(current)
            current = first
        # Later pieces continue the same word, so they are glued with no space.
        for piece in pieces[1:]:
            if len(current) + len(piece) <= width:
                current += piece
            else:
                lines.append(current)
                current = piece

    if current:
        lines.append(current)

    return "\n".join(lines)