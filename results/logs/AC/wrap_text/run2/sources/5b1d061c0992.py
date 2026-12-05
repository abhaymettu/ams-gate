import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words on a line and newlines between lines.

    A word longer than `width` is split into pieces: first after existing
    hyphens (each hyphen stays at the end of its piece), then any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same word are joined without a space, and a split word's first piece may
    share a line with the preceding word if it fits.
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

    # Build units as (chunk, starts_word). starts_word is True when the chunk
    # begins a new whitespace-delimited word (so a space separates it from the
    # previous chunk), and False when it continues the same word (glued).
    units = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            units.append((word, True))
            continue
        chunks = []
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                chunks.append(piece)
            else:
                # Hard-split pieces that are still too long.
                chunks.extend(piece[i:i + width] for i in range(0, len(piece), width))
        for k, chunk in enumerate(chunks):
            units.append((chunk, k == 0))

    # Greedy packing.
    lines = []
    cur = ""
    for chunk, starts_word in units:
        if not cur:
            cur = chunk
        elif starts_word:
            if len(cur) + 1 + len(chunk) <= width:
                cur += " " + chunk
            else:
                lines.append(cur)
                cur = chunk
        else:
            if len(cur) + len(chunk) <= width:
                cur += chunk
            else:
                lines.append(cur)
                cur = chunk
    if cur:
        lines.append(cur)
    return "\n".join(lines)