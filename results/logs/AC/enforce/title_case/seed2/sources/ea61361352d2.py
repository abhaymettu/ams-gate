import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL",
    "GPU", "CPU", "USA", "NATO",
})

# A word: letters/digits, optionally joined by internal apostrophes.
# A title token: one or more words joined by hyphens.
_APOS = "['\u2019]"
_WORD = rf"[^\W_]+(?:{_APOS}[^\W_]+)*"
_TITLE_TOKEN = re.compile(rf"{_WORD}(?:-{_WORD})*")
_POSSESSIVE = re.compile(r"(.+?)['\u2019][sS]")


def _render_acronym(word):
    """Return the uppercase form if word is a known acronym (optionally possessive), else None."""
    upper = word.upper()
    if upper in ACRONYMS:
        return upper
    m = _POSSESSIVE.fullmatch(word)
    if m and m.group(1).upper() in ACRONYMS:
        return m.group(1).upper() + word[len(m.group(1)):].lower()
    return None


def _render_word(word, force_cap):
    """Render a single hyphen-free word."""
    acronym = _render_acronym(word)
    if acronym is not None:
        return acronym
    if force_cap or word.lower() not in SMALL_WORDS:
        return word.capitalize()
    return word.lower()


def _render_token(token, force_cap):
    """Render a title token, applying hyphenated-word rules when needed."""
    parts = token.split("-")
    if len(parts) == 1:
        return _render_word(token, force_cap)

    n = len(parts)
    rendered = []
    for j, part in enumerate(parts):
        acronym = _render_acronym(part)
        if acronym is not None:
            rendered.append(acronym)
        elif j == 0 or j == n - 1:
            # First and last parts of a hyphenated word are always capitalized.
            rendered.append(part.capitalize())
        else:
            # Middle parts follow the small-word rule.
            rendered.append(_render_word(part, False))
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or after a colon),
    handles hyphenated words, uppercases known acronyms, and preserves
    attached punctuation.

    Raises:
        TypeError: if x is not a string.
        ValueError: if x contains no alphanumeric word.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(_TITLE_TOKEN.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between words
        out.append(gap)
        # A word is forced to capitalize if it is first, last, or follows a colon.
        force_cap = idx == first or idx == last or ":" in gap
        out.append(_render_token(m.group(0), force_cap))
        pos = m.end()
    out.append(text[pos:])

    return "".join(out)