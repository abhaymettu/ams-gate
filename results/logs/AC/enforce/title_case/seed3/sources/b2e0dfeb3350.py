def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    import re
    import unicodedata

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
        "of", "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })
    # A word is a run of Unicode letters/digits, optionally with internal apostrophes.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # Adjacent words form one hyphenated word only when hyphens alone separate them.
    hyphen_gap_re = re.compile(r"-+")

    def case_word(word, force):
        head = head_re.match(word).group()
        upper = head.upper()
        rest = word[len(head):].lower()
        if upper in acronyms:
            return upper + rest
        if len(head) > 1 and head.endswith("s") and upper[:-1] in acronyms:
            # Plural acronym, e.g. "GPUs", "APIs".
            return upper[:-1] + "s" + rest
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    def follows_colon(pos):
        # True if the nearest meaningful character before pos is a colon,
        # skipping whitespace and opening punctuation such as quotes or brackets.
        before = text[:pos].rstrip()
        while before and before[-1] != ":" and not before[-1].isalnum():
            before = before[:-1].rstrip()
        return before.endswith(":")

    # Collapse whitespace; NFC keeps decomposed accents inside their word.
    text = " ".join(unicodedata.normalize("NFC", x).split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    n = len(matches)
    link_prev = [False] * n
    link_next = [False] * n
    for i in range(1, n):
        gap = text[matches[i - 1].end():matches[i].start()]
        if hyphen_gap_re.fullmatch(gap):
            link_prev[i] = True
            link_next[i - 1] = True

    out = []
    pos = 0
    for i, m in enumerate(matches):
        force = (
            i == 0
            or i == n - 1
            or link_prev[i] != link_next[i]  # first or last part of a hyphenated word
            or follows_colon(m.start())
        )
        out.append(text[pos:m.start()])
        out.append(case_word(m.group(), force))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)