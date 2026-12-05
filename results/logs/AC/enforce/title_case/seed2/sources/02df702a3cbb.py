SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})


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
    """Return the uppercase form if piece is a known acronym, optionally
    possessive ('s or ’s, keeping the apostrophe the input used), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    if len(piece) >= 3 and piece[-2] in "'\u2019" and piece[-1] in "sS":
        base = piece[:-2].upper()
        if base in ACRONYMS:
            return base + piece[-2] + "s"
    return None


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (except after a colon), applies the
    same rules to hyphenated parts, uppercases known acronyms, and preserves
    attached punctuation.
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
            # Punctuation-only token: keep as-is; only a colon changes state.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        after_colon = ":" in suffix

        pieces = core.split("-")
        n = len(pieces)
        rendered = []
        for j, piece in enumerate(pieces):
            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
            elif n == 1:
                keep_cap = force_cap or piece.lower() not in SMALL_WORDS
                rendered.append(piece.capitalize() if keep_cap else piece.lower())
            elif j == 0 or j == n - 1:
                # First and last parts of a hyphenated word are always capitalized.
                rendered.append(piece.capitalize())
            else:
                # Middle parts follow the small-word rule.
                if piece.lower() in SMALL_WORDS:
                    rendered.append(piece.lower())
                else:
                    rendered.append(piece.capitalize())

        out.append(prefix + "-".join(rendered) + suffix)

    return " ".join(out)