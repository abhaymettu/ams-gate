SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})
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


def _render_word(piece, force_cap):
    """Render one hyphen-free piece: acronym, capitalized, or lowercase small word."""
    acronym = _render_acronym(piece)
    if acronym is not None:
        return acronym
    if force_cap or piece.lower() not in SMALL_WORDS:
        return piece.capitalize()
    return piece.lower()


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if any(not ch.isprintable() and not ch.isspace() for ch in x):
        raise ValueError("title contains control characters")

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
            # Pure punctuation token: keep as-is. A colon here makes the next word follow a colon.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []
        for j, piece in enumerate(pieces):
            # First and last parts of a hyphenated word are always capitalized;
            # other parts follow the same rule as a standalone word.
            edge_part = n > 1 and (j == 0 or j == n - 1)
            rendered.append(_render_word(piece, force_cap or edge_part))

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ":" in suffix

    return " ".join(out)