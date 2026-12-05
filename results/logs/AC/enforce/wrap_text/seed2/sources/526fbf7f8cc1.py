def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece); any piece still longer than width is
    hard-split every width characters. Pieces of one broken word are joined
    with no separator, so a line break inside a word never adds a space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    def chunks_of(word):
        # Short words are a single unbreakable unit.
        if len(word) <= width:
            return [word]
        # Long words: break after each hyphen, then hard-split oversize pieces.
        out = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                out.append(piece[i:i + width])
        return out

    lines = []
    current = ""

    def place(chunk, glue):
        # Append chunk to the current line with `glue` between them if it fits;
        # otherwise start a new line with chunk. `glue` is ignored when the
        # line is empty.
        nonlocal current
        if not current:
            current = chunk
        elif len(current) + len(glue) + len(chunk) <= width:
            current += glue + chunk
        else:
            lines.append(current)
            current = chunk

    for word in text.split():
        chunks = chunks_of(word)
        # The first chunk of a word is separated from the previous word by a
        # space. Later chunks of the same word join with no separator, so a
        # break inside a long word never introduces a space.
        place(chunks[0], " ")
        for chunk in chunks[1:]:
            place(chunk, "")

    if current:
        lines.append(current)

    return "\n".join(lines)