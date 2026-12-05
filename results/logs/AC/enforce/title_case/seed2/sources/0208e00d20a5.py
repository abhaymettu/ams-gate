import re

SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})

# A word is a run of letters/digits, optionally joined by apostrophes (' or ’)
# and hyphens. Punctuation and whitespace between words are preserved as-is.
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*(?:-[^\W_]+(?:['\u2019][^\W_]+)*)*")


def _render_acronym(part):
    """Return the uppercase form if part is a known acronym (optionally possessive), else None."""
    upper = part.upper()
    if upper in ACRONYMS:
        return upper
    if len(part) > 2 and upper.endswith(("'S", "\u2019S")) and upper[:-2] in ACRONYMS:
        return upper[:-2] + part[-2] + "s"  # keep the original apostrophe character
    return None


def _render_word(word, force_cap):
    """Render one word (possibly hyphenated). force_cap marks title-first/last or post-colon words."""
    parts = word.split("-")
    n = len(parts)
    rendered = []
    for j, part in enumerate(parts):
        acronym = _render_acronym(part)
        if acronym is not None:
            rendered.append(acronym)
            continue
        if n > 1 and (j == 0 or j == n - 1):
            # First and last part of a hyphenated word are always capitalized.
            rendered.append(part.capitalize())
        elif force_cap or part.lower() not in SMALL_WORDS:
            rendered.append(part.capitalize())
        else:
            rendered.append(part.lower())
    return "-".join(rendered)


def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and principal
    words, keeps small words lowercase (except after a colon), handles
    hyphenated words, uppercases known acronyms, and preserves punctuation.
    """
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one alphanumeric word")

    last_index = len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]
        out.append(gap)
        # A word is "immediately after a colon" when only punctuation/space
        # separates it from a preceding colon.
        after_colon = ":" in gap
        force_cap = idx == 0 or idx == last_index or after_colon
        out.append(_render_word(m.group(), force_cap))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)