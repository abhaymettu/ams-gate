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
    # Unicode-aware letters and digits. Internal apostrophes stay in the word.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Group words joined by exactly one hyphen with no spaces (feed-forward).
    groups = []
    for i, m in enumerate(matches):
        if i > 0 and text[matches[i - 1].end():m.start()] == "-":
            groups[-1].append(i)
        else:
            groups.append([i])

    # First and last part of each multi-part hyphenated word must be capitalized.
    hyphen_edge = set()
    for g in groups:
        if len(g) > 1:
            hyphen_edge.add(g[0])
            hyphen_edge.add(g[-1])

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):]
        if head.upper() in acronyms:
            return head.upper() + rest.lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    last = len(matches) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        prev_end = matches[i - 1].end() if i > 0 else 0
        # A colon anywhere between this word and the previous word counts.
        after_colon = i > 0 and ":" in text[prev_end:m.start()]
        force = i == 0 or i == last or after_colon or i in hyphen_edge
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)