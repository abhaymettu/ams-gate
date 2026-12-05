def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is broken into fragments: first at
    hyphens (each piece keeps its trailing hyphen), then any piece still
    longer than `width` is hard-split every `width` characters. Fragments of
    the same word are joined with no space between them.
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

    def fragments(word):
        # A word that fits is a single fragment.
        if len(word) <= width:
            return [word]
        # Long word: hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]] + [parts[-1]]
        out = []
        for piece in pieces:
            if not piece:
                continue
            # Hard-split any piece still too long into chunks of `width`.
            for i in range(0, len(piece), width):
                out.append(piece[i:i + width])
        return out

    lines = []
    current = ""
    # text.split() with no arguments also collapses all whitespace runs.
    for word in text.split():
        for k, frag in enumerate(fragments(word)):
            if k == 0:
                # First fragment of a word is separated from the previous word by a space.
                sep = " " if current else ""
            else:
                # Later fragments continue the same word, so no space is inserted.
                sep = ""
            if current and len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                if current:
                    lines.append(current)
                current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)