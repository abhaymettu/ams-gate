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

    # Unicode-aware letters/digits (no underscore). A word may contain internal
    # apostrophes (don't, NASA's). A compound is one or more words joined by
    # single hyphens with no whitespace (feed-forward, state-of-the-art).
    alnum = r"[^\W_]"
    word = rf"{alnum}+(?:['\u2019]{alnum}+)*"
    compound_re = re.compile(rf"{word}(?:-{word})*")
    head_re = re.compile(rf"{alnum}+")

    def case_word(part, force):
        head = head_re.match(part).group()
        if head.upper() in acronyms:
            return head.upper() + part[len(head):].lower()
        lowered = part.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not re.search(alnum, text):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(compound_re.finditer(text))
    pieces = [m.group().split("-") for m in matches]
    total = sum(len(parts) for parts in pieces)

    out = []
    prev_end = 0
    seen = 0
    for m, parts in zip(matches, pieces):
        gap = text[prev_end:m.start()]  # punctuation/space between compounds
        after_colon = ":" in gap
        prev_end = m.end()
        out.append(gap)

        n = len(parts)
        new_parts = []
        for pi, part in enumerate(parts):
            index = seen
            seen += 1
            # First/last part of a hyphenated word is always capitalized.
            edge = n > 1 and pi in (0, n - 1)
            force = (
                index == 0
                or index == total - 1
                or edge
                or (pi == 0 and after_colon)
            )
            new_parts.append(case_word(part, force))
        out.append("-".join(new_parts))

    out.append(text[prev_end:])
    return "".join(out)