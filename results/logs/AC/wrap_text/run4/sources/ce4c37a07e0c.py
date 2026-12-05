def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is first broken at hyphens (each piece
    keeps its trailing hyphen). Any piece still longer than `width` is
    hard-split every `width` characters. Pieces of the same word are joined
    with no separator, so only the first piece of a word is preceded by a space.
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

    def segments_for(word):
        """Return the non-empty segments of one word, each at most `width` long.

        Segments of the same word are meant to be joined without a space.
        """
        if len(word) <= width:
            return [word]
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        segs = []
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                segs.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                for i in range(0, len(piece), width):
                    segs.append(piece[i:i + width])
        return segs

    lines = []
    current = None  # None means no line is open yet
    for word in text.split():  # also collapses all whitespace runs
        for idx, seg in enumerate(segments_for(word)):
            if current is None:
                current = seg
            elif idx == 0:
                # First segment of a word: separated from the previous word by a space.
                if len(current) + 1 + len(seg) <= width:
                    current += " " + seg
                else:
                    lines.append(current)
                    current = seg
            else:
                # Continuation of the same word: no space between segments.
                if len(current) + len(seg) <= width:
                    current += seg
                else:
                    lines.append(current)
                    current = seg
    if current is not None:
        lines.append(current)

    return "\n".join(lines)