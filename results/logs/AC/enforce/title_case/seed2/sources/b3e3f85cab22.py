import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})

_APOSTROPHES = "'\u2019"
# A part is a run of letters/digits with optional internal apostrophes.
# A word is one or more parts joined by hyphens.
_PART = rf"[^\W_]+(?:[{_APOSTROPHES}][^\W_]+)*"
_WORD_RE = re.compile(rf"{_PART}(?:-{_PART})*")


def _capitalize(piece):
    """Uppercase the first letter or digit of piece and lowercase the rest."""
    lowered = piece.lower()
    for i, ch in enumerate(lowered):
        if ch.isalnum():
            return lowered[:i] + ch.upper() + lowered[i + 1:]
    return lowered


def _render_acronym(piece):
    """Return the uppercase acronym for piece (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    for apos in _APOSTROPHES:
        suffix = apos + "S"
        if upper.endswith(suffix) and upper[:-len(suffix)] in ACRONYMS:
            return upper[:-len(suffix)] + apos + "s"
    return None


def _render_word(word, force_cap):
    """Render one hyphen-joined word.

    force_cap is True when the whole word is first, last, or immediately
    after a colon. Then the small-word exception does not apply.
    """
    pieces = word.split("-")
    n = len(pieces)
    rendered = []
    for j, piece in enumerate(pieces):
        acronym = _render_acronym(piece)
        if acronym is not None:
            rendered.append(acronym)
            continue
        is_edge = n > 1 and (j == 0 or j == n - 1)
        if is_edge or force_cap or piece.lower() not in SMALL_WORDS:
            rendered.append(_capitalize(piece))
        else:
            rendered.append(piece.lower())
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase, handles hyphenated words, uppercases
    known acronyms (including possessives), and preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if any(not ch.isprintable() and not ch.isspace() for ch in x):
        raise ValueError("title contains non-printable characters")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    last = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation and spaces between words
        out.append(gap)
        after_colon = ":" in gap
        force_cap = idx == 0 or idx == last or after_colon
        out.append(_render_word(m.group(0), force_cap))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)