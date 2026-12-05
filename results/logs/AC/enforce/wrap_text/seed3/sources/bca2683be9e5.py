import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken at its existing hyphens; each
    hyphen stays at the end of its piece. Any piece still longer than `width`
    is hard-split into chunks of `width` characters. Every resulting token is
    non-empty and at most `width` characters long.
    """
    # ---- Validation -------------------------------------------------------
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple of (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # ---- Tokenize ---------------------------------------------------------
    # str.split() with no arguments collapses all runs of whitespace and
    # discards leading/trailing whitespace; no empty words are produced.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue

        # Break at hyphens. Each piece is a run of non-hyphens followed by a
        # hyphen (keeping the hyphen at the piece's end), or a trailing run of
        # non-hyphens. Together these pieces cover every character of the word.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long. Pieces that already
            # fit produce exactly one chunk.
            for start in range(0, len(piece), width):
                tokens.append(piece[start:start + width])

    # ---- Greedy line packing ---------------------------------------------
    lines = []
    current = ""
    for token in tokens:
        if not current:
            current = token
        elif len(current) + 1 + len(token) <= width:
            current += " " + token
        else:
            lines.append(current)
            current = token
    if current:
        lines.append(current)

    return "\n".join(lines)