import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is split into fragments: first after existing
    hyphens (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Fragments of
    the same word are joined with no space between them; a space separates
    different words.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if not isinstance(width, int) or isinstance(width, bool):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    hyphen_piece = re.compile(r"[^-]*-|[^-]+")

    lines = []
    current = ""
    for word in text.split():  # collapses all runs of whitespace
        # Build the fragments this word contributes. Every fragment is at most
        # `width` characters long.
        if len(word) <= width:
            fragments = [word]
        else:
            fragments = []
            for piece in hyphen_piece.findall(word):
                if len(piece) <= width:
                    fragments.append(piece)
                else:
                    for i in range(0, len(piece), width):
                        fragments.append(piece[i:i + width])

        for j, frag in enumerate(fragments):
            if j == 0:
                # First fragment of a new word: separated from the line by a space.
                sep = " " if current else ""
            else:
                # Continuation fragment of the same word: no space.
                sep = ""
            if current and len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                if current:
                    lines.append(current)
                current = frag

    if current:
        lines.append(current)
    return "\n".join(lines)