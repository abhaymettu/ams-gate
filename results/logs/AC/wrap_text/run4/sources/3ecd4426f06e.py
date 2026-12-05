def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces; the fragments of a single long word are joined with no
    space between them.

    A word longer than `width` is first broken at hyphens (each piece keeps
    its trailing hyphen). Any piece still longer than `width` is hard-split
    every `width` characters. A line break may fall between fragments of the
    same word, but a space is never inserted inside it.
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

    def fragments_of(word):
        """Split one word into fragments, each at most `width` characters.

        Fragments are returned in order. Concatenating them reproduces the
        word exactly.
        """
        if len(word) <= width:
            return [word]

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]

        out = []
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= width:
                out.append(piece)
            else:
                # Still too long: hard-split every `width` characters.
                out.extend(piece[i:i + width] for i in range(0, len(piece), width))
        return out

    # Greedy packing. The first fragment of a word is separated from the
    # previous content by a space. Later fragments of the same word are glued
    # to the previous fragment with no space, and a line break may occur
    # between them only when the glued fragment does not fit.
    lines = []
    current = ""
    for word in text.split():  # also collapses all whitespace runs
        for k, frag in enumerate(fragments_of(word)):
            if not current:
                current = frag
            elif k == 0:
                # Start of a new word: separated by a single space.
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                else:
                    lines.append(current)
                    current = frag
            else:
                # Continuation of the same word: no separator.
                if len(current) + len(frag) <= width:
                    current += frag
                else:
                    lines.append(current)
                    current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)