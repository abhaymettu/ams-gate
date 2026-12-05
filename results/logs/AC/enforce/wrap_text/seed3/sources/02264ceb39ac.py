import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width).

    Rules:
      1. Whitespace is collapsed (str.split() with no arguments).
      2. Words of length <= width are kept whole.
      3. A longer word is first broken after each existing hyphen; each
         hyphen stays at the end of its piece.
      4. Any piece still longer than width is hard-split every `width`
         characters.
      5. Tokens are packed greedily into lines of at most `width`
         characters, separated by single spaces, with lines joined by "\\n".

    Raises TypeError for a non-tuple/non-pair input, a non-str text, or a
    non-int (or bool) width. Raises ValueError for width <= 0.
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

    # Build tokens; every token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Each piece is a run of non-hyphens ending in a hyphen, or a
        # trailing run of non-hyphens. Together these cover every character.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                tokens.append(piece[start:start + width])

    # Greedy line packing.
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