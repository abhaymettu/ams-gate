import unicodedata

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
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
        suffix = apos + "S"
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            return upper[:-len(suffix)] + apos + "s"
    return None


def _render_piece(piece, capitalize):
    """Render one word or hyphen part, honoring acronyms first."""
    acronym = _render_acronym(piece)
    if acronym is not None:
        return acronym
    return piece.capitalize() if capitalize else piece.lower()


def _validate(x):
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    for ch in x:
        # Tabs and newlines are whitespace and are collapsed later; other control chars are rejected.
        if unicodedata.category(ch) == "Cc" and not ch.isspace():
            raise ValueError(f"control character {ch!r} is not allowed in a title")


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (except first, last, or directly after
    a colon), handles hyphenated words part by part, uppercases known
    acronyms (including possessives), and preserves attached punctuation.
    """
    _validate(x)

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
            # Pure punctuation token: keep as-is; it only affects the colon state.
            out.append(token)
            after_colon = ":" in token
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            if n > 1 and (j == 0 or j == n - 1):
                # First and last parts of a hyphenated word are always capitalized.
                capitalize = True
            else:
                # Single words and middle parts follow the small-word rule.
                capitalize = force_cap or piece.lower() not in SMALL_WORDS
            rendered.append(_render_piece(piece, capitalize))

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ":" in suffix

    return " ".join(out)