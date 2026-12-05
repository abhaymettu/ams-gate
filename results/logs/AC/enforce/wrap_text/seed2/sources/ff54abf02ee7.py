def solve(x):
    """Wrap text so every line has at most `width` characters.

    x is a pair (text, width). Whitespace is collapsed and words are packed
    greedily, separated by single spaces within a line and newlines between
    lines. A word longer than width is broken at its hyphens (each hyphen
    stays at the end of its piece), and any piece still longer than width is
    hard-split every width characters. Fragments from the same long word are
    joined without a space when they share a line.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Build fragments as (chunk, starts_word). starts_word is True when the
    # fragment begins a new word and must be preceded by a space if it shares
    # a line with earlier text; False when it continues the same long word.
    fragments = []
    for word in text.split():
        if len(word) <= width:
            fragments.append((word, True))
            continue
        new_word = True
        # Break at existing hyphens; each hyphen stays at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for i in range(0, len(piece), width):
                fragments.append((piece[i:i + width], new_word))
                new_word = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, starts_word in fragments:
        if not current:
            current = frag
        elif starts_word:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
        else:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)

    return "\n".join(lines)