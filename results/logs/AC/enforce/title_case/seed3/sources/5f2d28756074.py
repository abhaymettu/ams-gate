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
    # A word is a run of Unicode letters/digits (no underscore), optionally
    # with internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # A word is "immediately after a colon" when the gap since the previous
    # word is a colon followed only by non-letter, non-digit characters.
    after_colon_re = re.compile(r":[\W_]*$")

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    n = len(matches)

    # Group words into hyphenated compounds: adjacent words whose only
    # separator is exactly one hyphen.
    compound_id = [0] * n
    cid = 0
    for i in range(1, n):
        gap = text[matches[i - 1].end():matches[i].start()]
        if gap != "-":
            cid += 1
        compound_id[i] = cid

    members = {}
    for i, c in enumerate(compound_id):
        members.setdefault(c, []).append(i)

    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        prev_end = matches[i - 1].end() if i > 0 else 0
        gap_before = text[prev_end:m.start()]

        group = members[compound_id[i]]
        is_compound_edge = len(group) > 1 and i in (group[0], group[-1])
        is_after_colon = after_colon_re.search(gap_before) is not None
        force = i == 0 or i == n - 1 or is_compound_edge or is_after_colon

        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)