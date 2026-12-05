def solve(x):
    """Wrap text to a fixed display width.

    x is a (text, width) pair. Whitespace is collapsed and words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line. A word longer than `width` is split into
    pieces at its existing hyphens (each piece keeps its trailing hyphen);
    pieces are packed contiguously, with no inserted space between them.
    Any piece still longer than `width` is hard-split every `width` characters.
    """
    if not (isinstance(x, tuple) and len(x) == 2):
        raise TypeError("input must be a (text, width) tuple")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    # Each segment is (string, starts_new_word). A segment with
    # starts_new_word=False continues the previous segment with no space.
    segments = []
    for word in text.split():  # also collapses all whitespace runs
        if len(word) <= width:
            segments.append((word, True))
            continue

        # Hyphens are the preferred break points; each piece keeps its hyphen.
        parts = word.split("-")
        pieces = [p + "-" for p in parts[:-1]]
        if parts[-1]:
            pieces.append(parts[-1])

        first = True
        for piece in pieces:
            # Hard-split any piece still longer than width.
            for i in range(0, len(piece), width):
                segments.append((piece[i:i + width], first))
                first = False

    # Greedy packing.
    lines = []
    line = ""
    for seg, starts_word in segments:
        if not line:
            line = seg
        elif starts_word:
            if len(line) + 1 + len(seg) <= width:
                line += " " + seg
            else:
                lines.append(line)
                line = seg
        else:
            if len(line) + len(seg) <= width:
                line += seg
            else:
                lines.append(line)
                line = seg
    if line:
        lines.append(line)

    return "\n".join(lines)