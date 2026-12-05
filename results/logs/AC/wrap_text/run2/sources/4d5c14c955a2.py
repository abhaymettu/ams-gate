import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters. Words are separated by
    single spaces within a line. A word longer than `width` is first broken
    after existing hyphens (the hyphen stays on the piece), and any piece still
    longer than `width` is hard-split every `width` characters. Pieces of the
    same original word are joined with no space when they share a line.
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

    # Build (piece, word_id) tokens. Pieces with the same word_id came from
    # one original word and are joined with no space when on the same line.
    tokens = []
    for word_id, word in enumerate(text.split()):  # collapses all whitespace
        if len(word) <= width:
            tokens.append((word, word_id))
            continue
        # Break after each hyphen, keeping the hyphen at the end of its piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            if len(piece) <= width:
                tokens.append((piece, word_id))
            else:
                # Hard-split pieces that are still too long.
                for i in range(0, len(piece), width):
                    tokens.append((piece[i:i + width], word_id))

    # Greedy packing: single spaces between words, no space inside a word,
    # newlines between lines.
    lines = []
    current = ""
    prev_word = None
    for piece, word_id in tokens:
        if current:
            sep = "" if word_id == prev_word else " "
            if len(current) + len(sep) + len(piece) <= width:
                current += sep + piece
                prev_word = word_id
                continue
            lines.append(current)
        current = piece
        prev_word = word_id
    if current:
        lines.append(current)
    return "\n".join(lines)