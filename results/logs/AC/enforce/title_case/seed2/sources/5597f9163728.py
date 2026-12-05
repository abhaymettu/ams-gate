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
        suffix = apos + "S"
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            return upper[:-len(suffix)] + apos + "s"
    return None


def _capitalize_word(word):
    """Capitalize a principal word. Normalize all-lower/all-upper words, but keep mixed-case
    words such as 'JavaScript' or 'McDonald' intact apart from the first letter."""
    if word.isupper() or word.islower():
        return word.capitalize()
    return word[:1].upper() + word[1:]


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
            # Pure punctuation: keep it as-is. A colon in it arms the next word;
            # other punctuation (e.g. an opening quote or dash) does not clear the state.
            out.append(token)
            after_colon = after_colon or ":" in token
            continue

        force_cap = i == first or i == last or after_colon
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
                continue

            if n == 1:
                keep_cap = force_cap or piece.lower() not in SMALL_WORDS
            elif j == 0 or j == n - 1:
                # First and last parts of a hyphenated word are always capitalized.
                keep_cap = True
            else:
                # Middle parts follow the small-word rule.
                keep_cap = piece.lower() not in SMALL_WORDS

            rendered.append(_capitalize_word(piece) if keep_cap else piece.lower())

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ":" in token

    return " ".join(out)