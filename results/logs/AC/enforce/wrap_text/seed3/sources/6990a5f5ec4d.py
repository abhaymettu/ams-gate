import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken at existing hyphens (each hyphen stays at the end
    of its piece). Any piece still longer than `width` is hard-split every
    `width` characters. Pieces of one word are joined without a space; words
    are joined with a single space.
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

    # Each word becomes a list of non-empty segments, each at most `width`
    # characters. Segments of the same word must be joined with no separator.
    words = []
    for word in text.split():
        if len(word) <= width:
            words.append([word])
            continue
        segments = []
        # Hyphens are the first break points; each piece keeps its trailing hyphen.
        # The pattern covers every character of the word exactly once.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece that is still too long.
            for start in range(0, len(piece), width):
                segments.append(piece[start:start + width])
        words.append(segments)

    # Greedy line packing.
    lines = []
    current = ""
    for segments in words:
        for i, seg in enumerate(segments):
            if not current:
                current = seg
                continue
            # The first segment of a word follows a space; later segments
            # continue the same word directly.
            sep = " " if i == 0 else ""
            if len(current) + len(sep) + len(seg) <= width:
                current += sep + seg
            else:
                lines.append(current)
                current = seg
    if current:
        lines.append(current)

    return "\n".join(lines)