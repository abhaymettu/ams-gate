def solve(x):
    """Wrap text to a fixed width.

    x is (text, width). Whitespace is collapsed and words are packed greedily
    into lines of at most `width` characters, separated by single spaces.

    A word longer than width is split into segments: first after each hyphen
    (the hyphen stays at the end of its piece), then any piece still longer
    than width is hard-split every `width` characters. Segments of the same
    word are joined without a space when they share a line, so wrapping never
    inserts spaces into a word; a space only separates distinct words.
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

    # Each entry is one whitespace-delimited word as a list of segments.
    words = []
    for word in text.split():  # collapses all whitespace runs
        if len(word) <= width:
            words.append([word])
            continue
        segments = []
        # Break after every hyphen, keeping the hyphen at the end of its piece.
        # "a--b" -> "a-", "-", "b"; "-ab" -> "-", "ab"; "ab-" -> "ab-"
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                segments.append(piece)
            else:
                for i in range(0, len(piece), width):
                    segments.append(piece[i:i + width])
        words.append(segments)

    lines = []
    current = ""
    for segments in words:
        for k, seg in enumerate(segments):
            if not current:
                current = seg
                continue
            # First segment of a word follows a space; later segments of the
            # same word attach directly to the previous segment.
            sep = " " if k == 0 else ""
            if len(current) + len(sep) + len(seg) <= width:
                current += sep + seg
            else:
                lines.append(current)
                current = seg
    if current:
        lines.append(current)
    return "\n".join(lines)