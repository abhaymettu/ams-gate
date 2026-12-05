import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is split into pieces. Existing hyphens are
    preferred break points: each piece keeps its hyphen at the end. Any piece
    still longer than `width` is hard-split every `width` characters. Pieces
    of the same word are placed on a line with no separator between them;
    only distinct words are separated by a space.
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

    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    def pieces_of(word):
        """Split one word into non-empty pieces, each at most `width` long."""
        if len(word) <= width:
            return [word]
        out = []
        for piece in hyphen_piece.findall(word):  # covers the whole word
            if len(piece) <= width:
                out.append(piece)
            else:
                for i in range(0, len(piece), width):
                    out.append(piece[i:i + width])
        return out

    lines = []
    current = None  # None until the first piece is placed
    for word in text.split():  # collapses all runs of whitespace
        for index, piece in enumerate(pieces_of(word)):
            if current is None:
                current = piece
            elif index == 0:
                # Start of a new word: separate it with a single space.
                if len(current) + 1 + len(piece) <= width:
                    current += " " + piece
                else:
                    lines.append(current)
                    current = piece
            else:
                # Continuation of the same word: no separator.
                if len(current) + len(piece) <= width:
                    current += piece
                else:
                    lines.append(current)
                    current = piece
    if current is not None:
        lines.append(current)
    return "\n".join(lines)