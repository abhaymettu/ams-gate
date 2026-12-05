def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces.

    A word longer than width is split into chunks:
      1. First at hyphens; each hyphen stays at the end of its piece.
      2. Any piece still longer than width is hard-split every `width` characters.

    Chunks that come from the same word are joined without a space when they
    share a line, so "a--b" is never rendered as "a- - b".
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

    import re

    # Each token is (chunk, joined). joined=True means the chunk continues the
    # previous chunk of the same word, so no space goes between them on a line.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append((word, False))
            continue

        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        chunks = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                chunks.append(piece[i:i + width])

        tokens.append((chunks[0], False))
        for chunk in chunks[1:]:
            tokens.append((chunk, True))

    lines = []
    current = ""
    for chunk, joined in tokens:
        if not current:
            current = chunk
        elif joined and len(current) + len(chunk) <= width:
            current += chunk
        elif not joined and len(current) + 1 + len(chunk) <= width:
            current += " " + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)
    return "\n".join(lines)