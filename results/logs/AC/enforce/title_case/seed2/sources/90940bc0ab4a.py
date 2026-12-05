SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
_APOSTROPHES = ("'", "\u2019")


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _render_acronym(piece):
    """Return the uppercase form if piece is a known acronym (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    for apos in _APOSTROPHES:
        if upper.endswith(apos + "S") and upper[:-2] in ACRONYMS:
            return upper[:-2] + apos + "s"
    return None


def _render_piece(piece, force_cap):
    """Render one word or hyphen part: acronym, capitalized, or lowercase small word."""
    acronym = _render_acronym(piece)
    if acronym is not None:
        return acronym
    if not force_cap and piece.lower() in SMALL_WORDS:
        return piece.lower()
    return piece.capitalize()


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or right after a
    colon), applies the same rules to hyphenated parts, uppercases known
    acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    affixes = [_split_affixes(t) for t in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(affixes) if core]
    if not word_idx:
        raise ValueError("title must contain at least one alphanumeric word")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        prefix, core, suffix = affixes[i]

        if not core:
            # Pure punctuation token: keep as-is, track whether it carries a colon.
            out.append(token)
            after_colon = ":" in token
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            if n == 1:
                force = force_cap
            elif j == 0 or j == n - 1:
                # First and last part of a hyphenated word are always capitalized.
                force = True
            else:
                # Middle parts follow the same rule as the word as a whole.
                force = force_cap
            rendered.append(_render_piece(piece, force))

        out.append(prefix + "-".join(rendered) + suffix)
        # A colon anywhere in the trailing punctuation ("Part:", "Part:)", "Part:\"")
        # makes the next word follow a colon.
        after_colon = ":" in suffix

    return " ".join(out)