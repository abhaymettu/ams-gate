import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})

# A word part: letters/digits, optionally joined by apostrophes (don't, o'neil).
# Underscores and other punctuation are not word characters, so they are preserved as-is.
_PART = r"[^\W_]+(?:['\u2019][^\W_]+)*"
# A word: one or more parts joined by hyphens (state-of-the-art).
_WORD_RE = re.compile(_PART + r"(?:-" + _PART + r")*")
_APOS_RE = re.compile(r"['\u2019]")
# A colon followed only by whitespace or opening punctuation, up to the next word.
_AFTER_COLON_RE = re.compile(r":[\s\"'\u201c\u2018(\[{]*$")


def _case_piece(piece, capitalize):
    # Uppercase acronyms, including possessives such as NASA's -> NASA's.
    head = _APOS_RE.split(piece, maxsplit=1)[0]
    if head.upper() in _UPPERCASE_WORDS:
        return head.upper() + piece[len(head):].lower()
    if capitalize:
        return piece[:1].upper() + piece[1:].lower()
    return piece.lower()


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
    first, last = 0, len(matches) - 1

    out = []
    pos = 0  # end of the last word; text between words is copied verbatim
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])

        prev_end = matches[idx - 1].end() if idx > 0 else 0
        after_colon = bool(_AFTER_COLON_RE.search(text[prev_end:m.start()]))
        # A word is forced to capitalize if it is the first or last word
        # of the title, or it directly follows a colon.
        forced = idx in (first, last) or after_colon

        parts = m.group().split("-")
        n = len(parts)
        cased = []
        for j, part in enumerate(parts):
            if n > 1 and j in (0, n - 1):
                # Hyphenated: first and last parts are always capitalized.
                capitalize = True
            else:
                # Inner parts (or a single word) follow the small-word rule.
                capitalize = forced or part.lower() not in _SMALL_WORDS
            cased.append(_case_piece(part, capitalize))

        out.append("-".join(cased))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)