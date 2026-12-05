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
    for apostrophe in ("'", "\u2019"):
        if upper.endswith(apostrophe + "S") and upper[:-2] in ACRONYMS:
            # Keep the original apostrophe character and lowercase the "s".
            return upper[:-2] + piece[-2] + "s"
    return None


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or immediately
    after a colon), handles hyphenated words, uppercases known acronyms, and
    preserves attached punctuation.

    Raises TypeError for non-string input and ValueError for input with no
    alphanumeric word.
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
            # Punctuation-only token: keep as-is. A colon here carries over
            # to the next word; other punctuation does not reset it.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        force_cap = i in (first, last) or after_colon or ":" in prefix
        # A colon in the trailing punctuation (e.g. "Title:" or 'Title:"')
        # affects the next word only.
        after_colon = ":" in suffix

        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
                continue

            lower = piece.lower()
            # First and last part of a hyphenated word are always capitalized.
            edge = n > 1 and j in (0, n - 1)
            # Other parts follow the small-word rule, with the same
            # first/last/after-colon exception as a standalone word.
            if edge or force_cap or lower not in SMALL_WORDS:
                rendered.append(piece.capitalize())
            else:
                rendered.append(lower)

        out.append(prefix + "-".join(rendered) + suffix)

    return " ".join(out)