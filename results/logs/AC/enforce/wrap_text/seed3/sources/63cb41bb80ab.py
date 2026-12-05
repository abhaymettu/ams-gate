import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is broken into fragments. Breaks are made at
    existing hyphens first (each hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are glued together with no separator, so a
    broken word is never given spaces inside it.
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

    # Each word becomes a list of (fragment, glued) pairs. Every fragment is
    # non-empty and at most `width` characters. `glued` is True when the
    # fragment continues the previous fragment of the same word, so no
    # separator is inserted between them.
    piece_re = re.compile(r"[^-]*-|[^-]+")

    lines = []
    current = ""
    for word in text.split():
        if len(word) <= width:
            fragments = [(word, False)]
        else:
            fragments = []
            for piece in piece_re.findall(word):
                for start in range(0, len(piece), width):
                    chunk = piece[start:start + width]
                    fragments.append((chunk, len(fragments) > 0))

        for fragment, glued in fragments:
            if not current:
                current = fragment
                continue
            sep = "" if glued else " "
            if len(current) + len(sep) + len(fragment) <= width:
                current += sep + fragment
            else:
                lines.append(current)
                current = fragment

    if current:
        lines.append(current)

    return "\n".join(lines)