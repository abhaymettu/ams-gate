import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken after existing hyphens (the hyphen stays on the
    piece), and any piece still longer than `width` is hard-split every
    `width` characters. Pieces of the same word are joined with no separator
    when they share a line; words are separated by a single space.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def pieces_of(word):
        """Split one word into unbreakable pieces, each at most `width` long."""
        if len(word) <= width:
            return [word]
        out = []
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                out.append(piece)
            else:
                # Hard-split pieces that are still too long.
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    lines = []
    current = ""
    for word in text.split():  # collapses all runs of whitespace
        for k, piece in enumerate(pieces_of(word)):
            if not current:
                current = piece
                continue
            # The first piece of a word is preceded by a space; later pieces
            # of the same word are glued directly to the previous piece.
            sep = " " if k == 0 else ""
            if len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return "\n".join(lines)