def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than `width` is split into pieces: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. The pieces of
    one word are joined with no space between them. The first piece of a long
    word may follow a space on the current line; later pieces continue the word
    directly and start a new line when they do not fit.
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

    def split_long_word(word):
        """Return pieces, each of length <= width, whose concatenation is `word`."""
        pieces = []
        # Every character lands in exactly one piece; no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return pieces

    lines = []
    current = ""

    for word in text.split():
        if len(word) <= width:
            # Ordinary word: separated from the previous word by one space.
            if current and len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                if current:
                    lines.append(current)
                current = word
            continue

        # Long word: its pieces are glued together.
        first = True
        for piece in split_long_word(word):
            if first:
                # The first piece is a new word, so it takes a separating space.
                if current and len(current) + 1 + len(piece) <= width:
                    current += " " + piece
                else:
                    if current:
                        lines.append(current)
                    current = piece
                first = False
            else:
                # Continuation: no space, because it is the same word.
                if len(current) + len(piece) <= width:
                    current += piece
                else:
                    lines.append(current)
                    current = piece

    if current:
        lines.append(current)

    return "\n".join(lines)