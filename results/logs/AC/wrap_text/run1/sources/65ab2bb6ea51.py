def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily into lines of at most ``width`` characters. A word longer than
    ``width`` is broken first at its existing hyphens (the hyphen stays at the
    end of its piece), and any piece still longer than ``width`` is hard-split
    every ``width`` characters. Every resulting piece is then packed like a
    separate word, separated by a single space when it shares a line.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build the list of tokens. Each token is a non-empty piece of length <= width.
    tokens = []
    for word in text.split():
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break at existing hyphens, keeping each hyphen at the end of its piece.
        # The pattern covers every character of the word exactly once.
        for segment in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any segment that is still too long.
            for start in range(0, len(segment), width):
                tokens.append(segment[start:start + width])

    if not tokens:
        return ""

    # Greedy line packing: every token is separated by one space on a line.
    lines = []
    current = tokens[0]
    for piece in tokens[1:]:
        if len(current) + 1 + len(piece) <= width:
            current += " " + piece
        else:
            lines.append(current)
            current = piece
    lines.append(current)

    return "\n".join(lines)