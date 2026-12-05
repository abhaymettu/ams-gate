def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces within
    a line and newlines between lines.

    A word longer than width is broken first after each existing hyphen (the
    hyphen stays at the end of its piece). Any piece still longer than width is
    hard-split every `width` characters. Fragments of the same broken word are
    rejoined with no space when they share a line.
    """
    if not isinstance(x, tuple) or len(x) != 2:
        raise TypeError("input must be a 2-tuple (text, width)")
    text, width = x
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    if isinstance(width, bool) or not isinstance(width, int):
        raise TypeError("width must be an int")
    if width <= 0:
        raise ValueError("width must be positive")

    import re

    # Each fragment is (text, continues_previous_word).
    # Fragments with continues_previous_word=False start a new word and are
    # separated from the previous content by a space on the same line.
    # Fragments with continues_previous_word=True are pieces of the same
    # broken word and are joined with no space on the same line.
    fragments = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            fragments.append((word, False))
            continue
        first = True
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for seg in re.findall(r"[^-]*-|[^-]+", word):
            if len(seg) <= width:
                subs = [seg]
            else:
                subs = [seg[i:i + width] for i in range(0, len(seg), width)]
            for sub in subs:
                fragments.append((sub, not first))
                first = False

    lines = []
    current = ""
    for frag, continues in fragments:
        if not current:
            current = frag
        elif continues:
            if len(current) + len(frag) <= width:
                current += frag
            else:
                lines.append(current)
                current = frag
        else:
            if len(current) + 1 + len(frag) <= width:
                current += " " + frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)