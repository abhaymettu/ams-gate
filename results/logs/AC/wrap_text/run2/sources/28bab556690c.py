import re


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is first broken after existing hyphens (the
    hyphen stays at the end of its piece). Any piece still longer than `width`
    is hard-split every `width` characters. Fragments of the same word are
    joined with no separator; only distinct words are separated by a space.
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

    # Build fragments as (chunk, continues_previous_word) pairs.
    # The first fragment of each word has continues=False; every later
    # fragment of the same word has continues=True and is joined with no space.
    fragments = []
    for word in text.split():  # collapses all runs of whitespace
        if len(word) <= width:
            fragments.append((word, False))
            continue

        # Break after each hyphen, keeping the hyphen at the end of its piece.
        pieces = re.findall(r"[^-]*-|[^-]+", word)

        first = True
        for piece in pieces:
            if len(piece) <= width:
                chunks = [piece]
            else:
                # Hard-split pieces that are still too long.
                chunks = [piece[i:i + width] for i in range(0, len(piece), width)]
            for chunk in chunks:
                fragments.append((chunk, not first))
                first = False

    # Greedy packing: a fragment joins the current line if it fits, using a
    # space before a new word and no space before a continuation fragment.
    lines = []
    current = None
    for frag, continues in fragments:
        if current is None:
            current = frag
            continue
        sep = "" if continues else " "
        if len(current) + len(sep) + len(frag) <= width:
            current += sep + frag
        else:
            lines.append(current)
            current = frag
    if current is not None:
        lines.append(current)

    return "\n".join(lines)