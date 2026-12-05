def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width).
    - Whitespace runs are collapsed (str.split()).
    - Words are packed greedily into lines of at most `width` characters,
      separated by single spaces within a line and "\\n" between lines.
    - A word longer than `width` is first broken after each hyphen (the hyphen
      stays at the end of its piece). Any piece still longer than `width` is
      hard-split every `width` characters.

    Raises TypeError for a malformed input or a non-str text, a non-int width,
    or a bool width. Raises ValueError for a non-positive width.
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

    # Each piece ends just after a hyphen, or is a run with no hyphen.
    # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
    piece_re = re.compile(r"[^-]*-|[^-]+")

    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in piece_re.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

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