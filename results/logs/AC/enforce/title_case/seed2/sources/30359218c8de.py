SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}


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
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _cap(piece):
    """Uppercase the first alphanumeric character of piece and lowercase the rest."""
    for i, ch in enumerate(piece):
        if ch.isalnum():
            return piece[:i] + ch.upper() + piece[i + 1:].lower()
    return piece


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    for ch in x:
        if not ch.isspace() and not ch.isprintable():
            raise ValueError("title contains non-printable characters")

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
        ends_colon = token.endswith(":")

        if not core:
            # Pure punctuation token: keep as-is. A colon sets the state for the
            # next word; other punctuation leaves the state unchanged.
            out.append(token)
            if ends_colon:
                after_colon = True
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            if piece == "":
                rendered.append("")
                continue

            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
                continue

            lower = piece.lower()
            if n == 1:
                keep_cap = force_cap or lower not in SMALL_WORDS
            else:
                # First and last parts of a hyphenated word are always capitalized;
                # middle parts follow the small-word rule.
                keep_cap = j == 0 or j == n - 1 or lower not in SMALL_WORDS
            rendered.append(_cap(piece) if keep_cap else lower)

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ends_colon

    return " ".join(out)