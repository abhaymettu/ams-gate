import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A part is a run of letters/digits, optionally with internal apostrophes (don't, NASA's).
_PART = r"[^\W_]+(?:['’][^\W_]+)*"
# A word is one or more parts joined by hyphens (feed-forward).
_WORD_RE = re.compile(rf"{_PART}(?:-{_PART})*")
# Characters before the first apostrophe, used for acronym checks (NASA in NASA's).
_HEAD_RE = re.compile(r"[^'’]*")


def _case_part(part, capitalize):
    head = _HEAD_RE.match(part).group(0)
    rest = part[len(head):].lower()
    if head.upper() in _UPPERCASE_WORDS:
        return head.upper() + rest
    if capitalize:
        return head[:1].upper() + head[1:].lower() + rest
    return head.lower() + rest


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    for ch in x:
        if not ch.isspace() and not ch.isprintable():
            raise ValueError("x must not contain control characters")

    text = " ".join(x.split())  # collapse all whitespace to single spaces
    if not text:
        raise ValueError("x must not be empty")

    matches = list(_WORD_RE.finditer(text))
    if not matches:
        raise ValueError("x must contain at least one letter or digit")

    out = []
    pos = 0
    last_idx = len(matches) - 1
    for idx, m in enumerate(matches):
        separator = text[pos:m.start()]  # punctuation and spaces kept verbatim
        out.append(separator)

        # First and last words, and any word after a colon, are forced to capitalize.
        forced = idx == 0 or idx == last_idx or ":" in separator

        parts = m.group(0).split("-")
        n = len(parts)
        cased = []
        for j, part in enumerate(parts):
            # In a hyphenated word, the first and last parts are always capitalized.
            edge = n > 1 and (j == 0 or j == n - 1)
            capitalize = forced or edge or part.lower() not in _SMALL_WORDS
            cased.append(_case_part(part, capitalize))

        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)