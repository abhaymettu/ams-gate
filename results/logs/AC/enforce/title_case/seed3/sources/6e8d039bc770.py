def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Whitespace is collapsed to single spaces. The first and last word, and
    every principal word, are capitalized. Small words stay lowercase unless
    they are first, last, or directly after a colon. In a hyphenated word,
    the first and last parts are capitalized, and the small-word rule applies
    to the parts in between. Listed acronyms are rendered uppercase. Attached
    punctuation is preserved.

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
    # apostrophes (don't, NASA's, O'Neil). Underscore counts as punctuation.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    # Gap text that ends in a colon followed only by non-word characters.
    colon_gap_re = re.compile(r":[\W_]*$")

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())

    words = list(word_re.finditer(text))
    if not words:
        raise ValueError("title must contain at least one letter or digit")

    n = len(words)
    # joined[i]: word i is hyphen-linked to word i-1 (the only text between them is "-").
    joined = [False] * n
    # after_colon[i]: the text before word i ends in a colon plus optional punctuation.
    after_colon = [False] * n
    prev_end = 0
    for i, m in enumerate(words):
        gap = text[prev_end:m.start()]
        joined[i] = i > 0 and gap == "-"
        after_colon[i] = colon_gap_re.search(gap) is not None
        prev_end = m.end()

    # hyphen_edge[i]: word i is the first or last part of a hyphenated word.
    hyphen_edge = [False] * n
    for i in range(n):
        links_back = joined[i]
        links_forward = i + 1 < n and joined[i + 1]
        hyphen_edge[i] = links_back != links_forward

    pieces = []
    pos = 0
    for i, m in enumerate(words):
        force = i == 0 or i == n - 1 or after_colon[i] or hyphen_edge[i]
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)