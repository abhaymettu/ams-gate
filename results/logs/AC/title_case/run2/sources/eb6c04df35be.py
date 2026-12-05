import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# A word is a run of letters/digits, optionally joined by internal apostrophes
# (don't, NASA's) or hyphens (state-of-the-art). Everything between words
# (spaces, punctuation) is kept exactly as written.
_WORD_RE = re.compile(
    r"[^\W_]+(?:['\u2019][^\W_]+)*(?:-[^\W_]+(?:['\u2019][^\W_]+)*)*"
)


def _case_part(part, capitalize):
    """Case one part of a word (no hyphens inside it)."""
    # Check the base before any apostrophe so "NASA's" -> "NASA's".
    base = re.split(r"['\u2019]", part, maxsplit=1)[0]
    if base.upper() in _UPPERCASE_WORDS:
        return base.upper() + part[len(base):].lower()
    if capitalize:
        return part[:1].upper() + part[1:].lower()
    return part.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    if not text:
        raise ValueError("x must contain at least one word")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    last_index = len(matches) - 1
    out = []
    cursor = 0

    for idx, m in enumerate(matches):
        # Keep punctuation and spaces between words exactly as they are.
        gap = text[cursor:m.start()]
        out.append(gap)

        # The word right after a colon is forced to capitals, as are the first and last words.
        after_colon = ":" in gap
        forced = idx == 0 or idx == last_index or after_colon

        parts = m.group().split("-")
        last_part = len(parts) - 1
        cased = []
        for j, part in enumerate(parts):
            if len(parts) > 1:
                # Hyphenated: first and last parts are always capitalized;
                # inner parts follow the small-word rule.
                capitalize = j == 0 or j == last_part or part.lower() not in _SMALL_WORDS
            else:
                capitalize = forced or part.lower() not in _SMALL_WORDS
            cased.append(_case_part(part, capitalize))

        out.append("-".join(cased))
        cursor = m.end()

    out.append(text[cursor:])
    return "".join(out)