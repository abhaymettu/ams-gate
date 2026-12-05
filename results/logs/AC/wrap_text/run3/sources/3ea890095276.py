def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters.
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

    # Each match is a run of non-hyphens ending in a hyphen, or a trailing run
    # of non-hyphens. Every non-empty input is covered exactly once.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in hyphen_piece.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                tokens.extend(piece[i:i + width] for i in range(0, len(piece), width))

    lines = []
    current = []       # tokens on the current line
    current_len = 0    # length of the current line as rendered
    for tok in tokens:
        if not current:
            current = [tok]
            current_len = len(tok)
        elif current_len + 1 + len(tok) <= width:
            current.append(tok)
            current_len += 1 + len(tok)
        else:
            lines.append(" ".join(current))
            current = [tok]
            current_len = len(tok)
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)