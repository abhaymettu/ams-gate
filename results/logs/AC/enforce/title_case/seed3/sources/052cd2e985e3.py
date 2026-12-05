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

    # Letters and digits, Unicode-aware (underscore excluded).
    alnum = r"[^\W_]+"
    # A word: alphanumeric run with optional internal apostrophes (don't, NASA's).
    word = rf"{alnum}(?:['\u2019]{alnum})*"
    word_re = re.compile(word)
    alnum_re = re.compile(alnum)

    text = " ".join(x.split())
    if not alnum_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(word_re.finditer(text))

    # Group words joined by exactly one hyphen with no spaces (state-of-the-art).
    groups = []
    prev = None
    for m in matches:
        if prev is not None and text[prev.end():m.start()] == "-":
            groups[-1].append(m)
        else:
            groups.append([m])
        prev = m

    def after_colon(pos):
        # True if only non-alphanumeric characters separate a colon from pos.
        j = pos
        while j > 0 and not text[j - 1].isalnum():
            j -= 1
        return ":" in text[j:pos]

    # Hyphen rule: first and last part of a hyphenated word, plus
    # colon rule, force capitalization. Other words follow the small-word rule.
    forced = []
    for group in groups:
        for pi, m in enumerate(group):
            edge_part = len(group) > 1 and pi in (0, len(group) - 1)
            forced.append(edge_part or after_colon(m.start()))

    def render(w, force):
        lowered = w.lower()
        head = alnum_re.match(w).group()
        if head.upper() in acronyms:
            return head.upper() + w[len(head):].lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    last = len(matches) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        force = forced[i] or i == 0 or i == last
        pieces.append(text[pos:m.start()])
        pieces.append(render(m.group(), force))
        pos = m.end()
    pieces.append(text[pos:])
    return "".join(pieces)