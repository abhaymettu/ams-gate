import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A colon followed only by non-word characters, e.g. "Notes:", "Notes:\"", "(a):)".
_TRAILING_COLON = re.compile(r":[^\w]*$")


def _split_affixes(token):
    """Split a token into (leading punctuation, core, trailing punctuation).

    The core starts and ends with an alphanumeric character, or is empty.
    """
    start = 0
    while start < len(token) and not token[start].isalnum():
        start += 1
    end = len(token)
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[:start], token[start:end], token[end:]


def _render_acronym(core):
    """Return the uppercase form if core is a known acronym (optionally possessive), else None."""
    upper = core.upper()
    if upper in ACRONYMS:
        return upper
    if upper.endswith("'S") and upper[:-2] in ACRONYMS:
        return upper[:-2] + "'s"
    return None


def _render_piece(piece, force_cap):
    """Render one hyphen-separated part, keeping any punctuation wrapped around its word."""
    prefix, core, suffix = _split_affixes(piece)
    if not core:
        return piece
    acronym = _render_acronym(core)
    if acronym is not None:
        text = acronym
    elif force_cap or core.lower() not in SMALL_WORDS:
        text = core[:1].upper() + core[1:].lower()
    else:
        text = core.lower()
    return prefix + text + suffix


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.

    Raises TypeError for non-str input and ValueError for input with no words.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    cores = [_split_affixes(t)[1] for t in tokens]
    word_idx = [i for i, core in enumerate(cores) if core]
    if not word_idx:
        raise ValueError("title must contain at least one alphanumeric word")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        prefix, core, suffix = _split_affixes(token)

        if not core:
            # Pure punctuation token: keep as-is. It still counts as the
            # immediately preceding token for the colon rule.
            out.append(token)
        else:
            force = i == first or i == last or after_colon or ":" in prefix
            pieces = core.split("-")
            multi = len(pieces) > 1
            live = [j for j, p in enumerate(pieces) if _split_affixes(p)[1]]
            edge = {live[0], live[-1]} if multi and live else set()

            rendered = [
                _render_piece(piece, force or j in edge)
                for j, piece in enumerate(pieces)
            ]
            out.append(prefix + "-".join(rendered) + suffix)

        after_colon = bool(_TRAILING_COLON.search(token))

    return " ".join(out)