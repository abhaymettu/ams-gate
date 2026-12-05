import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken after existing hyphens (the hyphen stays on the
    piece), and any piece still longer than `width` is hard-split every
    `width` characters. Pieces of the same word are joined with no space;
    distinct words are joined with a single space.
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

    # Build segments as (piece, glued). `glued` is True when the piece is a
    # continuation of the same word, so it must follow with no space.
    segments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            segments.append((word, False))
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        first = True
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                segments.append((piece, not first))
                first = False
            else:
                # Hard-split pieces that are still too long.
                for i in range(0, len(piece), width):
                    segments.append((piece[i:i + width], not first))
                    first = False

    # Greedy packing.
    lines = []
    current = ""
    for seg, glued in segments:
        if not current:
            current = seg
        elif glued:
            if len(current) + len(seg) <= width:
                current += seg
            else:
                lines.append(current)
                current = seg
        else:
            if len(current) + 1 + len(seg) <= width:
                current += " " + seg
            else:
                lines.append(current)
                current = seg
    if current:
        lines.append(current)
    return "\n".join(lines)