import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word is a run of letters/digits, optionally joined by internal hyphens or apostrophes.
_WORD_RE = re.compile(r"[^\W_]+(?:-[^\W_]+|['\u2019][^\W_]+)*")
_POSSESSIVE_RE = re.compile(r"(.+)(['\u2019])[sS]")
# Opening quotes/brackets may sit between a colon and the next word without breaking "after a colon".
_OPENERS = frozenset("\"'\u201c\u2018\u00ab([{\u00bf\u00a1")


def _render_acronym(piece):
    """Return the uppercase form if piece is a known acronym (optionally possessive), else None."""
    upper = piece.upper()
    if upper in ACRONYMS:
        return upper
    m = _POSSESSIVE_RE.fullmatch(piece)
    if m and m.group(1).upper() in ACRONYMS:
        return m.group(1).upper() + m.group(2) + "s"
    return None


def _render_word(word, forced):
    """Render one word (possibly hyphenated).

    forced -- True if the word is the first or last word of the title,
              or immediately follows a colon.
    """
    pieces = word.split("-")
    n = len(pieces)
    rendered = []
    for j, piece in enumerate(pieces):
        acronym = _render_acronym(piece)
        if acronym is not None:
            rendered.append(acronym)
            continue

        lower = piece.lower()
        if n == 1:
            keep_cap = forced or lower not in SMALL_WORDS
        elif j == 0 or j == n - 1:
            # First and last part of a hyphenated word are always capitalized.
            keep_cap = True
        else:
            # Inner parts follow the small-word rule.
            keep_cap = lower not in SMALL_WORDS

        rendered.append(piece.capitalize() if keep_cap else lower)
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or immediately
    after a colon), handles hyphenated words, uppercases known acronyms
    (including possessives), and preserves attached punctuation.

    Raises:
        TypeError: if x is not a str.
        ValueError: if x has no words, or no alphanumeric words.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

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
        sep = text[pos:m.start()]
        out.append(sep)

        # Determine whether this word immediately follows a colon: only
        # whitespace and opening quotes/brackets may separate them.
        after_colon = False
        for ch in sep:
            if ch == ":":
                after_colon = True
            elif not (ch.isspace() or ch in _OPENERS):
                after_colon = False

        forced = idx == 0 or idx == last or after_colon
        out.append(_render_word(m.group(0), forced))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)