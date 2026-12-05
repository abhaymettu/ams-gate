def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line.

    A word longer than `width` is split into fragments. Hyphens are preferred
    break points, and each hyphen piece keeps its trailing hyphen. Any piece
    still longer than `width` is hard-split every `width` characters. Fragments
    of the same word are contiguous: they join with no space between them,
    whether they share a line or start a new one.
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

    def fragments_for(word):
        """Split a word longer than `width` into contiguous fragments."""
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        frags = []
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                frags.append(piece)
            else:
                for i in range(0, len(piece), width):
                    frags.append(piece[i:i + width])
        return frags

    lines = []
    current = ""

    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                lines.append(current)
                current = word
            continue

        # Long word: the first fragment may follow a space; later fragments
        # are direct continuations with no separator.
        for k, frag in enumerate(fragments_for(word)):
            if not current:
                current = frag
            elif k == 0:
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                else:
                    lines.append(current)
                    current = frag
            else:
                if len(current) + len(frag) <= width:
                    current += frag
                else:
                    lines.append(current)
                    current = frag

    if current:
        lines.append(current)

    return "\n".join(lines)