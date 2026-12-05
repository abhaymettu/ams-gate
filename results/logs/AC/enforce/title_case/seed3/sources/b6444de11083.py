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
    # A word is a run of Unicode letters/digits, optionally with internal
    # apostrophes (don't, NASA's, don\u2019t).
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

    last = len(matches) - 1
    out = []
    prev_end = 0
    for k, m in enumerate(matches):
        # Text between the previous word and this one (punctuation/hyphens/spaces).
        gap_before = text[prev_end:m.start()]
        gap_after = text[m.end():matches[k + 1].start()] if k < last else ""

        joins_prev = k > 0 and gap_before == "-"
        joins_next = gap_after == "-"
        after_colon = k > 0 and ":" in gap_before
        # Inside a hyphenated word, force only the first and last part.
        hyphen_edge = (joins_prev or joins_next) and not (joins_prev and joins_next)

        force = k == 0 or k == last or after_colon or hyphen_edge

        out.append(gap_before)
        out.append(case_word(m.group(), force))
        prev_end = m.end()

    out.append(text[prev_end:])
    return "".join(out)