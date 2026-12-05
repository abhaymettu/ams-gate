def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than width is split in two stages:
      1. Break after every hyphen, keeping the hyphen at the end of its piece.
         "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-".
      2. Any piece still longer than width is hard-split every `width` characters.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each piece is either a run of non-hyphens ending in a hyphen, or a
    # trailing run with no hyphen. Every character of the word is covered.
    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    # Stage 1: build the list of unbreakable tokens. Tokens are never empty,
    # because str.split() yields no empty words and the regex never matches
    # the empty string.
    tokens = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue
        for piece in hyphen_piece.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Stage 2: hard-split pieces that still do not fit.
                for i in range(0, len(piece), width):
                    tokens.append(piece[i:i + width])

    # Stage 3: greedy packing.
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