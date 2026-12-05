import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line. A word longer than `width` is broken into fragments:
    first after existing hyphens (the hyphen stays on its piece), then any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined without a space, so breaking a word
    never inserts whitespace into it.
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

    # Build (fragment, starts_new_word) pairs. A fragment with
    # starts_new_word=False continues the previous fragment of the same word.
    fragments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            fragments.append((word, True))
            continue
        first = True
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                fragments.append((piece, first))
                first = False
            else:
                # Hard-split pieces that are still too long.
                for i in range(0, len(piece), width):
                    fragments.append((piece[i:i + width], first))
                    first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, starts_new_word in fragments:
        if not current:
            current = frag
        elif starts_new_word:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
        else:
            # Continuation of a split word: no space between fragments.
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)