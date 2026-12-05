SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})


def _split_affixes(token):
    """Split a token into (leading punctuation, core word, trailing punctuation)."""
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _cap(piece):
    """Uppercase the first alphanumeric character of piece and lowercase the rest."""
    for i, ch in enumerate(piece):
        if ch.isalnum():
            return piece[:i] + ch.upper() + piece[i + 1:].lower()
    return piece


def _render_acronym(piece):
    """Return the uppercase form if piece is a known acronym (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _render_core(core, force_cap):
    """Render a core word (no outer punctuation), handling hyphenated parts."""
    pieces = core.split("-")
    n = len(pieces)
    rendered = []
    for j, piece in enumerate(pieces):
        if not piece:
            # Empty part from a doubled hyphen, e.g. "a--b": keep as-is.
            rendered.append(piece)
            continue

        acronym = _render_acronym(piece)
        if acronym is not None:
            rendered.append(acronym)
            continue

        if n == 1:
            keep_cap = force_cap or piece.lower() not in SMALL_WORDS
        elif j == 0 or j == n - 1:
            # First and last part of a hyphenated word are always capitalized.
            keep_cap = True
        else:
            # Middle parts follow the small-word rule.
            keep_cap = piece.lower() not in SMALL_WORDS

        rendered.append(_cap(piece) if keep_cap else piece.lower())
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or after a colon),
    handles hyphenated words, uppercases known acronyms, and preserves
    attached punctuation.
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
            # Pure punctuation token: keep as-is, but track colons for the next word.
            out.append(token)
            after_colon = ":" in token
            continue

        force_cap = i == first or i == last or after_colon
        out.append(prefix + _render_core(core, force_cap) + suffix)
        after_colon = ":" in suffix

    return " ".join(out)