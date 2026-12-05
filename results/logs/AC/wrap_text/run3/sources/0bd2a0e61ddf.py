def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters. Words are separated by a single
    space within a line. A word longer than width is first broken after each
    hyphen (the hyphen stays at the end of its piece); any piece still longer
    than width is hard-split every `width` characters. Pieces of the same word
    are joined with no inserted space, so the word's characters are preserved.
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

    # Each unit is (chunk, glued). glued=True means the chunk continues the
    # previous chunk of the same word and must be joined with no space.
    units = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            units.append((word, False))
            continue
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        pieces = re.findall(r"[^-]*-|[^-]+", word)
        chunks = []
        for piece in pieces:
            # Hard-split any piece still longer than width.
            for i in range(0, len(piece), width):
                chunks.append(piece[i:i + width])
        for idx, chunk in enumerate(chunks):
            units.append((chunk, idx > 0))

    lines = []
    current = ""
    for chunk, glued in units:
        if not current:
            current = chunk
        elif glued:
            if len(current) + len(chunk) <= width:
                current += chunk
            else:
                lines.append(current)
                current = chunk
        elif len(current) + 1 + len(chunk) <= width:
            current += " " + chunk
        else:
            lines.append(current)
            current = chunk
    if current:
        lines.append(current)
    return "\n".join(lines)