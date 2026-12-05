def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines. A word longer than `width` is
    first broken after existing hyphens (the hyphen stays on its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined with no space, even when they land
    on the same line.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build fragments as (chunk, continues_word). A fragment with
    # continues_word=True is a later piece of the same word and attaches
    # to the previous fragment with no separator.
    fragments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            fragments.append((word, False))
            continue

        # Split after each hyphen, keeping the hyphen at the end of its piece.
        pieces = []
        start = 0
        for idx, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:idx + 1])
                start = idx + 1
        if start < len(word):
            pieces.append(word[start:])

        # Hard-split every piece into chunks of at most `width` characters.
        first = True
        for piece in pieces:
            for i in range(0, len(piece), width):
                fragments.append((piece[i:i + width], not first))
                first = False

    # Greedy packing: a word boundary costs one space, a continuation costs none.
    lines = []
    current = ""
    for chunk, continues in fragments:
        if current:
            sep = "" if continues else " "
            if len(current) + len(sep) + len(chunk) <= width:
                current += sep + chunk
                continue
            lines.append(current)
        current = chunk
    if current:
        lines.append(current)
    return "\n".join(lines)