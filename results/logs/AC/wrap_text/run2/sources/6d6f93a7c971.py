import re

_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. A word longer than
    `width` is first broken after existing hyphens (the hyphen stays on the
    piece), and any piece still longer than `width` is hard-split every
    `width` characters.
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

    # Build the list of unbreakable tokens.
    tokens = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            tokens.append(word)
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        # Every piece is non-empty and the pieces cover the whole word.
        for piece in _PIECE_RE.findall(word):
            if len(piece) <= width:
                tokens.append(piece)
            else:
                # Hard-split pieces that are still too long.
                tokens.extend(
                    piece[i:i + width] for i in range(0, len(piece), width)
                )

    # Greedy packing: single spaces within a line, newlines between lines.
    lines = []
    parts = []
    length = 0  # length of " ".join(parts)
    for tok in tokens:
        if not parts:
            parts = [tok]
            length = len(tok)
        elif length + 1 + len(tok) <= width:
            parts.append(tok)
            length += 1 + len(tok)
        else:
            lines.append(" ".join(parts))
            parts = [tok]
            length = len(tok)
    if parts:
        lines.append(" ".join(parts))
    return "\n".join(lines)