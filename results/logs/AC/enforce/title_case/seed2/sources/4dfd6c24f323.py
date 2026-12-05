import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}

# Hyphen, en dash, and em dash all join parts of a hyphenated word.
# The capturing group keeps the separators so the original characters survive.
_DASH_SPLIT = re.compile(r"([-\u2013\u2014])")
_APOSTROPHES = "'\u2019"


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
    if (len(piece) > 2 and piece[-2] in _APOSTROPHES and piece[-1] in "sS"
            and piece[:-2].upper() in ACRONYMS):
        return piece[:-2].upper() + piece[-2] + "s"
    return None


def _render_core(core, force_cap):
    """Render a core word (no outer punctuation), handling hyphenated parts."""
    parts = _DASH_SPLIT.split(core)
    words = parts[0::2]
    seps = parts[1::2]
    n = len(words)
    rendered = []

    for j, piece in enumerate(words):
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
            keep_cap = piece.lower() not in SMALL_WORDS

        rendered.append(piece.capitalize() if keep_cap else piece.lower())

    result = rendered[0]
    for sep, part in zip(seps, rendered[1:]):
        result += sep + part
    return result


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if not all(c.isspace() or c.isprintable() for c in x):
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
            # Punctuation-only token: keep as-is. A colon sets the flag;
            # otherwise the flag carries over to the next word.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        force_cap = i == first or i == last or after_colon or ":" in prefix
        out.append(prefix + _render_core(core, force_cap) + suffix)
        after_colon = ":" in suffix

    return " ".join(out)