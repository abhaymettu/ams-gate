import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is broken into fragments: first after existing
    hyphens (the hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Fragments of
    the same word are joined with no space between them, so a line break is
    the only separator inside a broken word.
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

    # Each segment is (fragment, starts_word). starts_word is True when the
    # fragment begins a new word (so a space separates it from the previous
    # fragment on the same line), and False when it continues a broken word
    # (so it is glued to the previous fragment with no space).
    segments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            segments.append((word, True))
            continue
        first = True
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                subs = [piece]
            else:
                # Hard-split pieces that are still too long.
                subs = [piece[i:i + width] for i in range(0, len(piece), width)]
            for sub in subs:
                segments.append((sub, first))
                first = False

    # Greedy packing.
    lines = []
    current = ""
    for frag, starts_word in segments:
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