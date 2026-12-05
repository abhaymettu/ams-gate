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
                for i in range(0, len(piece), width):
                    out.append(piece[i:i + width])
        return out

    lines = []
    current = ""
    for word in text.split():  # also collapses all whitespace runs
        units = [word] if len(word) <= width else fragments(word)
        for idx, frag in enumerate(units):
            if idx == 0 and current:
                # First piece of a word is separated from the previous word by a space.
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                    continue
            elif idx > 0 and len(current) + len(frag) <= width:
                # Later fragments of the same word continue with no space.
                current += frag
                continue
            # Does not fit: start a new line with this fragment.
            if current:
                lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)