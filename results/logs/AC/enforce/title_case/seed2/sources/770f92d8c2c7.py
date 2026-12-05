import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})

# A word is a run of letters/digits, optionally joined by internal hyphens or
# apostrophes. Leading/trailing punctuation is never matched, so it is left intact.
_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
_POSSESSIVE_RE = re.compile(r"(.+)(['\u2019])[sS]")


def _render_part(part, capitalize):
    """Render one hyphen-free part: acronym, possessive acronym, or cased word."""
    upper = part.upper()
    if upper in ACRONYMS:
        return upper
    m = _POSSESSIVE_RE.fullmatch(part)
    if m and m.group(1).upper() in ACRONYMS:
        return m.group(1).upper() + m.group(2) + "s"
    return part.capitalize() if capitalize else part.lower()


def _render_word(word, force_cap):
    """Render one word. force_cap marks first/last word or a word after a colon."""
    parts = word.split("-")
    if len(parts) == 1:
        return _render_part(word, force_cap or word.lower() not in SMALL_WORDS)

    # Hyphenated: first and last parts are always capitalized; inner parts
    # follow the small-word rule.
    last = len(parts) - 1
    rendered = []
    for j, part in enumerate(parts):
        edge = j == 0 or j == last
        capitalize = edge or part.lower() not in SMALL_WORDS
        rendered.append(_render_part(part, capitalize))
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or after a colon),
    handles hyphenated words, uppercases known acronyms, and preserves
    punctuation exactly as written.

    Raises:
        TypeError: if x is not a str.
        ValueError: if x is empty, contains no alphanumeric word, or contains
            non-printable characters.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one word")
    if not text.isprintable():
        raise ValueError("title contains non-printable characters")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    last = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/space between previous word and this one
        out.append(gap)
        force_cap = idx == 0 or idx == last or ":" in gap
        out.append(_render_word(m.group(), force_cap))
        pos = m.end()
    out.append(text[pos:])

    return "".join(out)