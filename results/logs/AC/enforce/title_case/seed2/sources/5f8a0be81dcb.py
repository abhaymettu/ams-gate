SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})
POSSESSIVE_SUFFIXES = ("'S", "\u2019S")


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
    for suffix in POSSESSIVE_SUFFIXES:
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            apostrophe = piece[-2]  # keep the original apostrophe style
            return upper[:-2] + apostrophe + "s"
    return None


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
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
            # Punctuation-only token: keep as-is. A colon here sets the rule
            # for the next word; other punctuation leaves it unchanged.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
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
            elif piece.lower() in SMALL_WORDS:
                # Middle parts follow the small-word rule.
                rendered.append(piece.lower())
            else:
                rendered.append(piece.capitalize())

        out.append(prefix + "-".join(rendered) + suffix)
        # Only a colon in this word's trailing punctuation affects the next word.
        after_colon = ":" in suffix

    return " ".join(out)