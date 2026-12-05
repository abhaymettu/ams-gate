def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    with single spaces inside a line and newlines between lines.

    A word longer than width is broken first after each hyphen (the hyphen stays
    at the end of its piece). Any piece still longer than width is hard-split
    every `width` characters. Fragments of one split word are joined without a
    space, both within a line and across a line break.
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

    # Each entry is one whitespace-delimited word as a list of fragments.
    # A word that fits is a single fragment; a split word has several.
    words = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            words.append([word])
            continue
        frags = []
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                frags.append(piece)
            else:
                frags.extend(piece[i:i + width] for i in range(0, len(piece), width))
        words.append(frags)

    lines = []
    current = ""
    for frags in words:
        for idx, frag in enumerate(frags):
            if not current:
                current = frag
            elif idx == 0 and len(current) + 1 + len(frag) <= width:
                # Start of a word: separate from the previous word by one space.
                current += " " + frag
            elif idx > 0 and len(current) + len(frag) <= width:
                # Continuation of a split word: no space inside the original word.
                current += frag
            else:
                lines.append(current)
                current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)