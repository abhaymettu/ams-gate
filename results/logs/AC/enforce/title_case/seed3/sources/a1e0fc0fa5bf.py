def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    import re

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
    # apostrophes (don't, NASA's). Underscore is excluded.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # Characters that may sit between a colon and the word it introduces
    # (for example an opening quote or bracket).
    opener_chars = frozenset("\"'\u2018\u201c([{\u00ab\u00bf\u00a1")

    def follows_colon(text, pos):
        # True if the word starting at ``pos`` is immediately introduced by a colon,
        # ignoring whitespace and opening punctuation in between.
        j = pos
        while j > 0 and (text[j - 1].isspace() or text[j - 1] in opener_chars):
            j -= 1
        return j > 0 and text[j - 1] == ":"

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

    # Words joined by a single hyphen with no spaces form one hyphenated word.
    n = len(matches)
    linked_before = [False] * n
    linked_after = [False] * n
    for i in range(1, n):
        if text[matches[i - 1].end():matches[i].start()] == "-":
            linked_before[i] = True
            linked_after[i - 1] = True

    last = n - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        # Force capitalization for: the first and last word of the title,
        # the word immediately after a colon, and the first and last part
        # of a hyphenated word (exactly one neighbouring link).
        force = (
            i == 0
            or i == last
            or follows_colon(text, m.start())
            or linked_before[i] != linked_after[i]
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)