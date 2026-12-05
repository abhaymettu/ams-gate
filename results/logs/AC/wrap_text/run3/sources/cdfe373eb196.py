def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily,
    separated by single spaces inside a line and newlines between lines.

    A word longer than width is broken into pieces. Break points are after
    each hyphen (the hyphen stays at the end of its piece). Any piece still
    longer than width is hard-split every `width` characters. Pieces of the
    same word are joined with no separator when they share a line; a space is
    used only between different words.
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

    def pieces_of(word):
        if len(word) <= width:
            return [word]
        out = []
        # Each match is a run of non-hyphens ending in a hyphen, or a trailing
        # run of non-hyphens. Together they cover every character of the word.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                out.append(piece)
            else:
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    lines = []
    cur = ""
    for word in text.split():  # collapses all whitespace runs
        for idx, piece in enumerate(pieces_of(word)):
            if not cur:
                cur = piece
                continue
            # The first piece of a word follows a space. Later pieces of the
            # same word attach directly to the previous piece.
            sep = " " if idx == 0 else ""
            if len(cur) + len(sep) + len(piece) <= width:
                cur += sep + piece
            else:
                lines.append(cur)
                cur = piece
    if cur:
        lines.append(cur)
    return "\n".join(lines)