def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily.
    A word longer than width is first broken after each hyphen (the hyphen stays
    at the end of its piece); any piece still longer than width is hard-split
    every `width` characters. Fragments of one word are joined without a space
    when they share a line; separate words are joined with a single space.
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

    # Each word becomes a list of fragments. A word that fits is one fragment.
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
                for i in range(0, len(piece), width):
                    frags.append(piece[i:i + width])
        words.append(frags)

    lines = []
    current = ""
    for frags in words:
        for k, frag in enumerate(frags):
            if not current:
                current = frag
            elif k == 0:
                # Start of a new word: separate it from the previous word by one space.
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                else:
                    lines.append(current)
                    current = frag
            else:
                # Continuation of the same word: no space between fragments.
                if len(current) + len(frag) <= width:
                    current += frag
                else:
                    lines.append(current)
                    current = frag
    if current:
        lines.append(current)
    return "\n".join(lines)