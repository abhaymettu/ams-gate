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

    # Unicode-aware letter or digit (underscore excluded).
    alnum = r"[^\W_]"
    # One hyphen-free word: letters/digits with optional internal apostrophes (don't, NASA's).
    part_pat = rf"{alnum}+(?:['\u2019]{alnum}+)*"
    part_re = re.compile(part_pat)
    head_re = re.compile(rf"{alnum}+")
    # A hyphenated word: one or more parts joined by single hyphens.
    word_re = re.compile(rf"{part_pat}(?:-{part_pat})*")

    def case_part(piece, force):
        head = head_re.match(piece).group()
        if head.upper() in acronyms:
            return head.upper() + piece[len(head):].lower()
        lowered = piece.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    def after_colon(text, pos):
        # True if the word starting at ``pos`` is preceded by a colon,
        # with only non-alphanumeric characters (spaces, quotes, brackets) between.
        i = pos - 1
        while i >= 0 and not text[i].isalnum() and text[i] != ":":
            i -= 1
        return i >= 0 and text[i] == ":"

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    last = len(matches) - 1
    pieces = []
    pos = 0
    for idx, m in enumerate(matches):
        chain = m.group()
        force_first = idx == 0 or after_colon(text, m.start())
        force_last = idx == last
        parts = list(part_re.finditer(chain))
        out = [text[pos:m.start()]]
        p = 0
        for j, sub in enumerate(parts):
            is_first = j == 0
            is_last = j == len(parts) - 1
            force = (is_first and force_first) or (is_last and force_last)
            out.append(chain[p:sub.start()])
            out.append(case_part(sub.group(), force))
            p = sub.end()
        out.append(chain[p:])
        pieces.append("".join(out))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)