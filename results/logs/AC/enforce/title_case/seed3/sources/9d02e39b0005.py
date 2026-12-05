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
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU",
        "USA", "NATO",
    })

    # A word is a run of Unicode letters/digits (underscore excluded), with
    # optional internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    core_re = re.compile(r"[^\W_]+")

    # Collapse whitespace; split/join also strips leading and trailing space.
    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Hyphenated words: consecutive words separated by exactly one "-".
    groups = []
    for i, m in enumerate(matches):
        if i > 0 and text[matches[i - 1].end():m.start()] == "-":
            groups[-1].append(i)
        else:
            groups.append([i])
    group_of = {}
    for g in groups:
        for pos, i in enumerate(g):
            group_of[i] = (pos, len(g))

    def after_colon(i):
        if i == 0:
            return False
        gap = text[matches[i - 1].end():matches[i].start()]
        return ":" in gap

    def case_word(word, force):
        core = core_re.match(word).group()
        rest = word[len(core):]
        if core.upper() in acronyms:
            return core.upper() + rest.lower()
        if core[-1:].lower() == "s" and core[:-1].upper() in acronyms:
            return core[:-1].upper() + "s" + rest.lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    last = len(matches) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        idx_in_group, size = group_of[i]
        force = (
            i == 0
            or i == last
            or after_colon(i)
            or (size > 1 and idx_in_group in (0, size - 1))
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)