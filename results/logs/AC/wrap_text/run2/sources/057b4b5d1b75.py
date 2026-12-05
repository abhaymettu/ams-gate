import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces. A word longer than `width` is split into fragments: it is first
    broken after existing hyphens (the hyphen stays on its piece), and any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined with no separator, so the word's
    characters are preserved; a line break inside a split word inserts
    nothing.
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

    def fragments(word):
        # Pieces of a single word. Concatenating them reproduces the word
        # exactly, and every fragment has length in [1, width].
        if len(word) <= width:
            return [word]
        pieces = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                pieces.append(piece)
            else:
                pieces.extend(
                    piece[i:i + width] for i in range(0, len(piece), width)
                )
        return pieces

    lines = []
    current = ""  # the line being built; empty only before the first fragment
    for word in text.split():  # collapses all runs of whitespace
        for k, frag in enumerate(fragments(word)):
            if not current:
                current = frag
                continue
            # The first fragment of a word is preceded by a space separator.
            # Later fragments of the same word attach directly to the previous one.
            sep = " " if k == 0 else ""
            if len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                lines.append(current)
                current = frag  # starts a new line, so no separator
    if current:
        lines.append(current)
    return "\n".join(lines)