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
    # A word is one or more Unicode letters/digits, optionally joined by
    # internal apostrophes (don't, NASA's). Hyphens and other punctuation
    # are never part of a word.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    apostrophe_re = re.compile(r"['\u2019]")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    n = len(matches)

    def case_word(word, force):
        base = apostrophe_re.split(word, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + word[len(base):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Words joined only by a hyphen (no spaces or other characters) form
    # one hyphenated compound.
    links = [
        text[matches[i].end():matches[i + 1].start()] == "-"
        for i in range(n - 1)
    ]

    force = []
    for i, m in enumerate(matches):
        prev_linked = i > 0 and links[i - 1]
        next_linked = i < n - 1 and links[i]
        prev_end = matches[i - 1].end() if i > 0 else 0
        # Only the gap before this word can contain a colon; a word counts
        # as "after a colon" if a colon sits between it and the previous word.
        after_colon = ":" in text[prev_end:m.start()]
        # prev_linked != next_linked is True only for the first or last part
        # of a compound; middle parts follow the small-word rule.
        force.append(
            i == 0
            or i == n - 1
            or after_colon
            or prev_linked != next_linked
        )

    out = []
    pos = 0
    for i, m in enumerate(matches):
        out.append(text[pos:m.start()])
        out.append(case_word(m.group(), force[i]))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)