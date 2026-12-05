def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters. Words are separated by a single
    space within a line and by newlines between lines.

    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece). Any piece still longer than width is hard-split
    every `width` characters. Fragments of one word are joined with no space,
    so a split word is never altered, only broken across lines.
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

    # Each token is (fragment, starts_word). A fragment that starts a word is
    # separated from the previous fragment by a space; a continuation fragment
    # of the same word is joined to it with no space.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, True))
            continue

        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        first = True
        for piece in pieces:
            if len(piece) <= width:
                chunks = [piece]
            else:
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                tokens.append((chunk, first))
                first = False

    lines = []
    current = ""
    for frag, starts_word in tokens:
        if not current:
            current = frag
            continue
        sep = " " if starts_word else ""
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)