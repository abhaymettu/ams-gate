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
    # A word is a run of Unicode letters/digits (underscore excluded), optionally
    # with internal apostrophes (don't, NASA's). Everything else is punctuation.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def gap_before(i):
        # Text between word i-1 and word i; contains only punctuation/whitespace.
        return text[matches[i - 1].end():matches[i].start()]

    n = len(matches)
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        first = i == 0
        last = i == n - 1
        after_colon = not first and ":" in gap_before(i)
        hy_prev = not first and gap_before(i) == "-"
        hy_next = not last and gap_before(i + 1) == "-"
        # In a hyphenated word, the first and last parts are forced; middle
        # parts follow the small-word rule. Exactly one hyphen neighbour means
        # the word is an edge part.
        force = first or last or after_colon or (hy_prev != hy_next)
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)