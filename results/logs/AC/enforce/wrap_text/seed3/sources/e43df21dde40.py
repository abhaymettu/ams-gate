import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line; lines are separated by newlines.

    A word longer than `width` is split into chunks, each at most `width`
    characters. Existing hyphens are the preferred break points, and each
    hyphen stays at the end of its piece. Any piece still longer than `width`
    is hard-split every `width` characters. Chunks from the same word are
    joined with no separator; a space is used only between different words.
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

    lines = []
    current = None  # None until the first chunk is placed

    for word in text.split():
        # Build the chunks for this word. Every chunk is non-empty and
        # at most `width` characters long.
        if len(word) <= width:
            chunks = [word]
        else:
            chunks = []
            # Hyphens are the first break points; each piece keeps its hyphen.
            for piece in re.findall(r"[^-]*-|[^-]+", word):
                # Hard-split any piece that is still too long.
                for start in range(0, len(piece), width):
                    chunks.append(piece[start:start + width])

        for i, chunk in enumerate(chunks):
            if current is None:
                current = chunk
                continue
            # A space separates words; chunks of the same word join directly.
            sep = " " if i == 0 else ""
            if len(current) + len(sep) + len(chunk) <= width:
                current += sep + chunk
            else:
                lines.append(current)
                current = chunk

    if current is not None:
        lines.append(current)

    return "\n".join(lines)