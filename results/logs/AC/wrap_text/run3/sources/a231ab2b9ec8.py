def solve(x):
    """Wrap text to a fixed width.

    x is (text, width), where text is a str and width is a positive int.

    Rules:
      * Whitespace runs are collapsed (str.split() with no arguments).
      * Words are packed greedily into lines of at most `width` characters,
        separated by single spaces within a line and by newlines between lines.
      * A word longer than `width` is first broken after each hyphen; the
        hyphen stays at the end of its piece. Any piece still longer than
        `width` is hard-split every `width` characters.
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

    # Each match is either "<non-hyphens>-" (ends with a hyphen) or a trailing
    # run of non-hyphens. Matches are never empty, so no empty tokens arise.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in hyphen_piece.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    lines = []
    current = ""
    for tok in tokens:
        if not current:
            current = tok
        elif len(current) + 1 + len(tok) <= width:
            current += " " + tok
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)
    return "\n".join(lines)