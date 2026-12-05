import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is broken into chunks: it is first split at
    existing hyphens (each hyphen stays at the end of its piece), and any piece
    still longer than `width` is hard-split every `width` characters. A broken
    word always starts on a fresh line, and its chunks are joined directly with
    no space between them. The last chunk may share a line with following words.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple of (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    lines = []
    current = ""  # the line being built; empty means no line in progress

    for word in text.split():
        if len(word) <= width:
            # Ordinary word: separated from the current line by one space.
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                lines.append(current)
                current = word
            continue

        # Long word: it starts on a fresh line.
        if current:
            lines.append(current)
            current = ""

        # Build the chunks of this word. Hyphens are the first break points,
        # each piece keeps its trailing hyphen, and any piece still too long
        # is hard-split every `width` characters.
        chunks = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for start in range(0, len(piece), width):
                chunks.append(piece[start:start + width])

        # Pack the chunks with no separator: they are parts of one word.
        for chunk in chunks:
            if not current:
                current = chunk
            elif len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk

    if current:
        lines.append(current)

    return "\n".join(lines)