import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}

# A word is letters/digits, optionally joined by internal apostrophes, and
# optionally joined into hyphenated compounds. Everything between words
# (spaces, attached punctuation) is preserved exactly as written.
_WORD_RE = re.compile(
    r"[^\W_]+(?:['\u2019][^\W_]+)*(?:-[^\W_]+(?:['\u2019][^\W_]+)*)*"
)


def _cap(s):
    """Uppercase the first character and lowercase the rest."""
    return s[:1].upper() + s[1:].lower()


def _render_acronym(piece):
    """Return the uppercase form if piece is a known acronym (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    if len(piece) > 2 and upper[-2:] == "'S" or (len(piece) > 2 and upper[-2:] == "\u2019S"):
        base = upper[:-2]
        if base in ACRONYMS:
            return base + piece[-2] + "s"
    return None


def _render_word(word, force_cap):
    """Render one word (possibly hyphenated) with title-case rules."""
    pieces = word.split("-")
    n = len(pieces)
    rendered = []
    for j, piece in enumerate(pieces):
        acronym = _render_acronym(piece)
        if acronym is not None:
            rendered.append(acronym)
        elif n == 1:
            small = piece.lower() in SMALL_WORDS
            rendered.append(piece.lower() if small and not force_cap else _cap(piece))
        elif j == 0 or j == n - 1:
            # First and last parts of a hyphenated word are always capitalized.
            rendered.append(_cap(piece))
        elif piece.lower() in SMALL_WORDS:
            # Middle small parts stay lowercase (e.g. "State-of-the-Art").
            rendered.append(piece.lower())
        else:
            rendered.append(_cap(piece))
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms, and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    normalized = " ".join(x.split())
    if not normalized:
        raise ValueError("title must contain at least one word")

    matches = list(_WORD_RE.finditer(normalized))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    last_index = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        separator = normalized[pos:m.start()]
        out.append(separator)
        # A word is "after a colon" when a colon appears in the separator
        # directly before it, regardless of attached quotes or brackets.
        after_colon = idx > 0 and ":" in separator
        force_cap = idx == 0 or idx == last_index or after_colon
        out.append(_render_word(m.group(), force_cap))
        pos = m.end()
    out.append(normalized[pos:])

    return "".join(out)