import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})

# A word is a run of letters/digits, optionally with internal apostrophes,
# optionally joined by hyphens to further such runs. Everything outside a
# match (spaces, attached punctuation) is left untouched.
_WORD_RE = re.compile(r"\w+(?:['’]\w+)*(?:-\w+(?:['’]\w+)*)*")

# Characters that may sit between a colon and the next word without breaking
# "immediately after a colon", e.g. Title: "The Thing".
_OPENERS = "\"'([{“‘"


def _render_acronym(part):
    """Return the uppercase form if part is a known acronym (optionally possessive), else None."""
    upper = part.upper()
    if upper in ACRONYMS:
        return upper
    # Possessive, e.g. "NASA's" or "NASA’s": the acronym stays uppercase, "'s" is lowercase.
    if len(upper) > 2 and upper[-2] in "'’" and upper[-1] == "S" and upper[:-2] in ACRONYMS:
        return upper[:-2] + upper[-2] + "s"
    return None


def _render_word(word, force_cap):
    """Case one word, applying the hyphen rules. force_cap marks first/last/after-colon."""
    parts = word.split("-")
    n = len(parts)
    rendered = []
    for j, part in enumerate(parts):
        acronym = _render_acronym(part)
        if acronym is not None:
            rendered.append(acronym)
            continue
        edge = n > 1 and (j == 0 or j == n - 1)  # first/last part of a hyphenated word
        cap = edge or force_cap or part.lower() not in SMALL_WORDS
        rendered.append(part.capitalize() if cap else part.lower())
    return "-".join(rendered)


def _follows_colon(text, start):
    """True if the word starting at `start` immediately follows a colon (ignoring spaces and opening quotes/brackets)."""
    i = start
    while i > 0 and (text[i - 1].isspace() or text[i - 1] in _OPENERS):
        i -= 1
    return i > 0 and text[i - 1] == ":"


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (unless first, last, or immediately
    after a colon), handles hyphenated words, uppercases known acronyms, and
    preserves attached punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])
        force_cap = idx == first or idx == last or _follows_colon(text, m.start())
        out.append(_render_word(m.group(0), force_cap))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)