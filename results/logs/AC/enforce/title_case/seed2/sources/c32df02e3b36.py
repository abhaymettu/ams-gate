import re
import unicodedata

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


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or directly after
    a colon), handles hyphenated words part by part, uppercases known
    acronyms, and preserves attached punctuation.

    Raises TypeError for non-string input and ValueError for empty input,
    input without any alphanumeric word, or input containing control
    characters other than ordinary whitespace.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    for ch in x:
        if unicodedata.category(ch).startswith("C") and not ch.isspace():
            raise ValueError(f"title contains control character {ch!r}")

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
            # Pure punctuation token: keep as-is, track whether it ends a colon run.
            out.append(token)
            after_colon = ":" in token
            continue

        # A word is forced to capitalize if it is first, last, directly after
        # a colon, or preceded by a colon in its own leading punctuation.
        force_cap = i == first or i == last or after_colon or ":" in prefix
        pieces = core.split("-")
        n = len(pieces)
        rendered = []

        for j, piece in enumerate(pieces):
            acronym = _render_acronym(piece)
            if acronym is not None:
                rendered.append(acronym)
                continue

            if n > 1 and (j == 0 or j == n - 1):
                # First and last part of a hyphenated word are always capitalized.
                keep_cap = True
            else:
                # Principal parts are capitalized; small words stay lowercase
                # unless the whole word is first, last, or after a colon.
                keep_cap = force_cap or piece.lower() not in SMALL_WORDS

            rendered.append(piece.capitalize() if keep_cap else piece.lower())

        out.append(prefix + "-".join(rendered) + suffix)
        after_colon = ":" in suffix

    return " ".join(out)