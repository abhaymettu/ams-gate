SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
APOSTROPHES = ("'", "\u2019")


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
    for apos in APOSTROPHES:
        suffix = apos + "S"
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            return upper[:-len(suffix)] + apos + "s"
    return None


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
            # Pure punctuation token: keep as-is, track whether a colon precedes the next word.
            out.append(token)
            after_colon = ":" in token
            continue

        # Word-level exceptions: first/last word, word after a colon, or a colon attached before it.
        force_cap = i in (first, last) or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
                continue
            # First and last part of a hyphenated word are always capitalized.
            edge_part = n > 1 and j in (0, n - 1)
            # Inner parts and single words follow the small-word rule.
            keep_cap = edge_part or (n == 1 and force_cap) or piece.lower() not in SMALL_WORDS
            rendered.append(piece.capitalize() if keep_cap else piece.lower())

        out.append(prefix + "-".join(rendered) + suffix)
        # A colon at the end of this token (even before closing punctuation) affects the next word.
        after_colon = ":" in suffix

    return " ".join(out)