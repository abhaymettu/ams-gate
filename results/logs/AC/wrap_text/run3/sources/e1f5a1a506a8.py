def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces.

    A word longer than width is split into fragments: first after each hyphen
    (the hyphen stays at the end of its piece), then any piece still longer than
    width is hard-split every `width` characters. Fragments of the same word are
    joined with no separator, so a word is only separated by a space from the
    word before it.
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

    lines = []
    current = ""
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            pieces = [word]
        else:
            pieces = []
            # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
            for piece in re.findall(r"[^-]*-|[^-]+", word):
                if len(piece) <= width:
                    pieces.append(piece)
                else:
                    pieces.extend(
                        piece[i:i + width] for i in range(0, len(piece), width)
                    )

        for idx, piece in enumerate(pieces):
            if not current:
                current = piece
                continue
            # Only the first fragment of a word is separated from the previous
            # content by a space; later fragments continue the same word.
            sep = " " if idx == 0 else ""
            if len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
            else:
                lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return "\n".join(lines)