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
    # apostrophes (don't, NASA's).
    word_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(word_pat)
    # A hyphenated word: two or more words joined by single hyphens.
    hyphen_group_re = re.compile(rf"{word_pat}(?:-{word_pat})+")
    head_re = re.compile(r"[^\W_]+")
    # A colon followed only by whitespace up to the given position.
    colon_re = re.compile(r":\s*\Z")

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = word.lower()
        if not force and lowered in small_words:
            return lowered
        return lowered[:1].upper() + lowered[1:]

    text = " ".join(x.split())
    words = list(word_re.finditer(text))
    if not words:
        raise ValueError("title must contain at least one letter or digit")

    # Start offsets of the first and last part of every hyphenated word.
    hyphen_forced = set()
    for g in hyphen_group_re.finditer(text):
        parts = list(word_re.finditer(g.group()))
        hyphen_forced.add(g.start() + parts[0].start())
        hyphen_forced.add(g.start() + parts[-1].start())

    last = len(words) - 1
    out = []
    pos = 0
    for i, m in enumerate(words):
        start = m.start()
        after_colon = colon_re.search(text, 0, start) is not None
        force = (
            i == 0
            or i == last
            or after_colon
            or start in hyphen_forced
        )
        out.append(text[pos:start])
        out.append(case_word(m.group(), force))
        pos = m.end()
    out.append(text[pos:])

    return "".join(out)