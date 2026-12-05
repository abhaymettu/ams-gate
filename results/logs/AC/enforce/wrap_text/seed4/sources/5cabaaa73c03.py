def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed, then words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines. A word longer than `width` is first split
    after each existing hyphen (the hyphen stays at the end of its piece). Any
    piece still longer than `width` is hard-split every `width` characters.
    Fragments of the same word are joined with no space between them; fragments
    of different words are joined with one space.
    """
    import re

    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("x must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # For each word, build its list of fragments. Every fragment has length
    # between 1 and width. Fragments of one word are contiguous in the output.
    words = []
    for word in text.split():
        if len(word) <= width:
            words.append([word])
            continue
        frags = []
        # Hyphen-terminated pieces, plus a trailing hyphen-free remainder if any.
        # Every character belongs to exactly one piece and no piece is empty.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                frags.append(piece)
            else:
                frags.extend(piece[i:i + width] for i in range(0, len(piece), width))
        words.append(frags)

    # Greedy packing at fragment level.
    lines = []
    current = ""
    cur_word = None  # index of the word that supplied the last fragment on `current`
    for wi, frags in enumerate(words):
        for frag in frags:
            if not current:
                current = frag
            else:
                sep = "" if wi == cur_word else " "
                if len(current) + len(sep) + len(frag) <= width:
                    current += sep + frag
                else:
                    lines.append(current)
                    current = frag
            cur_word = wi
    if current:
        lines.append(current)

    return "\n".join(lines)