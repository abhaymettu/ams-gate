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

    # A word is a run of Unicode letters/digits ([^\W_] excludes underscore),
    # optionally with internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # For each word: its match, the start of its space-delimited token,
    # and its hyphen-part index within that token.
    info = []
    for m in matches:
        tok_start = text.rfind(" ", 0, m.start()) + 1
        part = text.count("-", tok_start, m.start())
        info.append((m, tok_start, part))

    # Lowest and highest hyphen-part index holding a word, per token.
    bounds = {}
    for _, tok_start, part in info:
        lo, hi = bounds.get(tok_start, (part, part))
        bounds[tok_start] = (min(lo, part), max(hi, part))

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    last = len(info) - 1
    pieces = []
    pos = 0
    prev_end = 0
    for k, (m, tok_start, part) in enumerate(info):
        lo, hi = bounds[tok_start]
        # The word is immediately after a colon if a colon appears in the
        # gap of non-word text between the previous word and this one.
        after_colon = ":" in text[prev_end:m.start()]
        force = (
            k == 0
            or k == last
            or after_colon
            or (lo != hi and part in (lo, hi))
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), force))
        pos = m.end()
        prev_end = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)