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

    # Letters and digits (Unicode-aware). A word may contain internal apostrophes.
    apos = "['\u2019]"
    word_pat = r"[^\W_]+(?:" + apos + r"[^\W_]+)*"
    word_re = re.compile(word_pat)
    # A hyphenated word: one or more words joined by single hyphens.
    compound_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    head_re = re.compile(r"[^\W_]+")
    # The text before a word ends with a colon, allowing trailing punctuation/space.
    colon_before_re = re.compile(r":\W*\Z")

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())

    # Flatten every word in order: (start, end, is_edge_part, follows_colon).
    words = []
    for cm in compound_re.finditer(text):
        spans = [(cm.start() + m.start(), cm.start() + m.end())
                 for m in word_re.finditer(cm.group())]
        follows_colon = colon_before_re.search(text[:cm.start()]) is not None
        n = len(spans)
        for idx, (s, e) in enumerate(spans):
            words.append((
                s,
                e,
                n > 1 and idx in (0, n - 1),   # first/last part of a hyphenated word
                follows_colon and idx == 0,    # word immediately after a colon
            ))

    if not words:
        raise ValueError("title must contain at least one letter or digit")

    # Rebuild the text, changing only word spans so all punctuation is kept.
    last = len(words) - 1
    pieces = []
    pos = 0
    for k, (s, e, edge, colon) in enumerate(words):
        force = edge or colon or k == 0 or k == last
        pieces.append(text[pos:s])
        pieces.append(case_word(text[s:e], force))
        pos = e
    pieces.append(text[pos:])
    return "".join(pieces)