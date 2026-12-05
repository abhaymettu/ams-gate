def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than `width` is split into pieces: first after each existing
    hyphen (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same word are joined with no separator, so a line break may fall inside a
    word but never introduces a space inside it.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each word becomes a list of chunks. Every chunk is non-empty and has
    # length <= width. Chunks of the same word are glued together (no space).
    words = []
    for word in text.split():
        if len(word) <= width:
            words.append([word])
            continue

        # Split after each hyphen; the hyphen stays with its piece.
        pieces = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-":
                pieces.append(word[start:i + 1])
                start = i + 1
        if start < len(word):
            pieces.append(word[start:])

        # Hard-split any piece that is still too long.
        chunks = []
        for piece in pieces:
            if len(piece) <= width:
                chunks.append(piece)
            else:
                chunks.extend(piece[i:i + width] for i in range(0, len(piece), width))
        words.append(chunks)

    # Greedy line packing.
    lines = []
    current = ""
    for word_chunks in words:
        for k, chunk in enumerate(word_chunks):
            if not current:
                current = chunk
                continue
            # First chunk of a word is separated from the previous text by a
            # space; later chunks of the same word are glued on directly.
            sep = " " if k == 0 else ""
            if len(current) + len(sep) + len(chunk) <= width:
                current += sep + chunk
            else:
                lines.append(current)
                current = chunk
    if current:
        lines.append(current)

    return "\n".join(lines)