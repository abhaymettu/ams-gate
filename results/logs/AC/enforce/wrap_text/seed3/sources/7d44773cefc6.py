def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words on a line and newlines between lines.

    A word longer than `width` is first broken at its existing hyphens; each
    hyphen stays at the end of its piece. Any piece still longer than `width`
    is hard-split into chunks of `width` characters.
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

    # Build tokens. Every token is non-empty and at most `width` characters.
    tokens = []
    for word in text.split():  # str.split() collapses all whitespace runs
        if len(word) <= width:
            tokens.append(word)
            continue

        # Break at hyphens; each piece keeps its trailing hyphen.
        # "a--b" -> ["a-", "-", "b"]; "-ab" -> ["-", "ab"]; "ab-" -> ["ab-"].
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])

        for piece in pieces:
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