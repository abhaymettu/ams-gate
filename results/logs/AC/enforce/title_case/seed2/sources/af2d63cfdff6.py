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
    upper = piece.upper().replace("\u2019", "'")
    if upper in ACRONYMS:
        return upper
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _render_piece(piece, cap):
    """Render one hyphen-free word piece as an acronym, Capitalized, or lowercase."""
    acronym = _render_acronym(piece)
    if acronym is not None:
        return acronym
    return piece.capitalize() if cap else piece.lower()


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or immediately
    after a colon), handles hyphenated words, uppercases known acronyms, and
    preserves attached punctuation.

    Raises TypeError for non-str input and ValueError for input with no
    words or no alphanumeric content.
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
            # Pure punctuation token: keep as-is. Only a colon carries over.
            out.append(token)
            after_colon = ":" in token
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            if not piece:
                rendered.append("")
                continue
            if n == 1:
                cap = force_cap or piece.lower() not in SMALL_WORDS
            elif j == 0 or j == n - 1:
                # First and last parts of a hyphenated word are always capitalized.
                cap = True
            else:
                # Middle parts follow the small-word rule.
                cap = piece.lower() not in SMALL_WORDS
            rendered.append(_render_piece(piece, cap))

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ":" in token

    return " ".join(out)