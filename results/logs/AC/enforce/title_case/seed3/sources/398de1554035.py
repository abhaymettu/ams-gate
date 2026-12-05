import re


def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
        "of", "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })

    # A word: a run of Unicode letters/digits, optionally with internal apostrophes
    # (don't, NASA's). Underscore is excluded.
    word = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    # A token: one word, or several words joined directly by hyphens (state-of-the-art).
    token_re = re.compile(rf"{word}(?:-{word})*")
    head_re = re.compile(r"[^\W_]+")
    # True when only non-alphanumeric characters separate the position from a preceding colon.
    colon_re = re.compile(r":[\W_]*\Z")
    alnum_re = re.compile(r"[^\W_]")

    def case_part(part, force):
        head = head_re.match(part).group()
        if head.upper() in acronyms:
            return head.upper() + part[len(head):].lower()
        lowered = part.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not alnum_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(token_re.finditer(text))
    last = len(matches) - 1

    pieces = []
    pos = 0
    for k, m in enumerate(matches):
        parts = m.group().split("-")
        if len(parts) == 1:
            # Standalone word: forced if first, last, or immediately after a colon.
            after_colon = colon_re.search(text, 0, m.start()) is not None
            force = k == 0 or k == last or after_colon
            cased = case_part(parts[0], force)
        else:
            # Hyphenated word: first and last parts are capitalized; inner parts
            # follow the small-word rule.
            n = len(parts)
            cased = "-".join(
                case_part(p, i == 0 or i == n - 1) for i, p in enumerate(parts)
            )
        pieces.append(text[pos:m.start()])
        pieces.append(cased)
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)