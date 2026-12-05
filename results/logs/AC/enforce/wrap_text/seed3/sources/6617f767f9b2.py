import re

def solve(x):
    """Wrap text to a fixed display width.

    x is a pair (text, width). Whitespace is collapsed, then words are packed
    greedily into lines of at most `width` characters, separated by single
    spaces within a line and newlines between lines.

    A word longer than `width` is first broken at existing hyphens (each hyphen
    stays at the end of its piece). Any piece still longer than `width` is
    hard-split every `width` characters. Fragments of a broken word are joined
    with no space between them; a space separates distinct words only.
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

    def fragments_of(word):
        # Each fragment is non-empty, at most `width` characters, and the
        # fragments concatenate back to `word`.
        if len(word) <= width:
            return [word]
        frags = []
        # Hyphen pieces: each keeps its trailing hyphen. Every character of
        # the word lands in exactly one piece.
        for piece in re.findall(r"[^-]*-|[^-]+", word):
            # Hard-split any piece still too long.
            for start in range(0, len(piece), width):
                frags.append(piece[start:start + width])
        return frags

    lines = []
    current = ""
    for word in text.split():
        first = True
        for frag in fragments_of(word):
            # A new word is preceded by a space; continuation fragments of the
            # same broken word are glued directly to the previous fragment.
            sep = " " if first else ""
            if current and len(current) + len(sep) + len(frag) <= width:
                current += sep + frag
            else:
                if current:
                    lines.append(current)
                current = frag
            first = False
    if current:
        lines.append(current)

    return "\n".join(lines)