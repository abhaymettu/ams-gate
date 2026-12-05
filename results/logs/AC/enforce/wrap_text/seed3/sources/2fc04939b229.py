import re

_PIECE_RE = re.compile(r"[^-]*-|[^-]+")


def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, with single spaces
    between words and newlines between lines.

    A word longer than `width` is split into fragments:
      1. Existing hyphens are the first break points; each hyphen stays at the
         end of its piece.
      2. Any piece still longer than `width` is hard-split every `width`
         characters.

    Fragments of the same word are joined with no separator, so a split word
    is never given a space inside it.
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
    current = ""

    for word in text.split():
        if len(word) <= width:
            fragments = [word]
        else:
            fragments = []
            # The pattern covers every character of the word: each match is a
            # run of non-hyphens ending in a hyphen, or a trailing run without one.
            for piece in _PIECE_RE.findall(word):
                for start in range(0, len(piece), width):
                    fragments.append(piece[start:start + width])

        for i, frag in enumerate(fragments):
            if not current:
                current = frag
            elif i == 0:
                # First fragment of a word: separated from the previous word by a space.
                if len(current) + 1 + len(frag) <= width:
                    current += " " + frag
                else:
                    lines.append(current)
                    current = frag
            else:
                # Continuation fragment of the same word: no separator.
                if len(current) + len(frag) <= width:
                    current += frag
                else:
                    lines.append(current)
                    current = frag

    if current:
        lines.append(current)

    return "\n".join(lines)