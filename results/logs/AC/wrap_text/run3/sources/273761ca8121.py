def solve(x):
    """Wrap text to a fixed display width.

    x is (text, width). Whitespace is collapsed and words are packed greedily,
    separated by single spaces within a line and newlines between lines.

    A word longer than width is split into segments: first at hyphens (each
    hyphen stays at the end of its piece), then any segment still longer than
    width is hard-split every `width` characters. Segments of one word are
    contiguous, so they are joined without a separator when they share a line;
    a space is only used between different words.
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

    lines = []
    current = ""  # content of the line being built; never empty once started

    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                lines.append(current)
                current = word
            continue

        # Oversized word: break after each hyphen, then hard-split any piece
        # that is still too long. Every segment is now at most `width` chars.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        segments = []
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            for i in range(0, len(piece), width):
                segments.append(piece[i:i + width])

        # The first segment behaves like an ordinary word: it may join the
        # current line after a space. Later segments continue the same word,
        # so they join with no separator or start a new line.
        first = True
        for seg in segments:
            if first:
                if current and len(current) + 1 + len(seg) <= width:
                    current += " " + seg
                else:
                    if current:
                        lines.append(current)
                    current = seg
                first = False
            else:
                if len(current) + len(seg) <= width:
                    current += seg
                else:
                    lines.append(current)
                    current = seg

    if current:
        lines.append(current)
    return "\n".join(lines)