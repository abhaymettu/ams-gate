def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters. Fragments of the same word are joined without a
    space; distinct words are separated by a single space.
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

    # Each fragment is (string, glue). glue=True means the fragment continues
    # the previous fragment of the same word, so no space is inserted between them.
    fragments = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            fragments.append((word, False))
            continue
        first = True
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks = [piece]
            else:
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                fragments.append((chunk, not first))
                first = False

    lines = []
    current = ""
    for frag, glue in fragments:
        if not current:
            current = frag
        elif glue:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        elif len(current) + 1 + len(frag) <= width:
            current += " " + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)