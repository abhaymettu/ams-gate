def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is broken after each hyphen (the hyphen stays at
    the end of its piece); any piece still longer than width is hard-split
    every `width` characters. Fragments of one split word are joined without
    a space; separate words are joined with a single space.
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

    # Each segment is (fragment, glue). glue=True means the fragment continues
    # an earlier fragment of the same word and must be attached to it with no
    # space between them.
    segments = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            segments.append((word, False))
            continue
        first = True
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                frags = [piece]
            else:
                frags = [piece[i:i + width] for i in range(0, len(piece), width)]
            for frag in frags:
                segments.append((frag, not first))
                first = False

    lines = []
    current = ""
    for frag, glue in segments:
        if not current:
            current = frag
            continue
        sep = "" if glue else " "
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)