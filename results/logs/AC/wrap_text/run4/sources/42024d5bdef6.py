def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces. A word longer than `width` is broken into pieces: first at
    hyphens (each piece keeps its trailing hyphen), then any piece still longer
    than `width` is hard-split every `width` characters. Pieces of the same
    word are joined with no space between them; they only start a new line
    when they do not fit on the current one.
    """
    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def pieces_of(word):
        """Return the pieces of one word, each at most `width` characters."""
        if len(word) <= width:
            return [word]

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        hyphen_pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]

        pieces = []
        for piece in hyphen_pieces:
            if not piece:
                continue
            if len(piece) <= width:
                pieces.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                for i in range(0, len(piece), width):
                    pieces.append(piece[i:i + width])
        return pieces

    lines = []
    current = None  # None means no line has been started yet.
    for word in text.split():  # also collapses all whitespace runs
        sep = " "  # a word's first piece is separated from the previous word
        for piece in pieces_of(word):
            if current is None:
                current = piece
            elif len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
            else:
                lines.append(current)
                current = piece
            sep = ""  # later pieces of the same word attach directly
    if current is not None:
        lines.append(current)

    return "\n".join(lines)