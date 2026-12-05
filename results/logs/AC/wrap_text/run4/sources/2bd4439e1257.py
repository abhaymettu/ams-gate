def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is broken first at hyphens (each piece
    keeps its trailing hyphen), then any piece still longer than `width` is
    hard-split every `width` characters. Fragments of the same word are joined
    with no space between them; fragments of different words are joined with
    one space.
    """
    import re

    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each unit is (fragment, glue). glue is " " when the fragment begins a
    # new word and "" when it continues the previous word's fragments.
    units = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            units.append((word, " "))
            continue

        # Hyphens are legal break points; each piece keeps its trailing hyphen.
        # The pattern yields non-empty pieces only, covering the whole word.
        pieces = re.findall(r"[^-]*-|[^-]+", word)
        first = True
        for piece in pieces:
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Still too long: hard-split every `width` characters.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                units.append((chunk, " " if first else ""))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, glue in units:
        if not current:
            current = frag
        elif len(current) + len(glue) + len(frag) <= width:
            current += glue + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)