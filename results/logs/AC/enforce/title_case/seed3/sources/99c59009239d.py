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

    # A word: Unicode letters/digits, optionally with internal apostrophes (don't, NASA's).
    part = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    # A hyphenated word: one or more words joined by hyphens (state-of-the-art).
    compound_re = re.compile(part + r"(?:-" + part + r")*")
    part_re = re.compile(part)
    # A colon followed only by whitespace or opening quotes/brackets, up to the word.
    colon_before_re = re.compile(r":[\s\"'\u2018\u201c(\[{]*$")
    lead_re = re.compile(r"[^\W_]+")

    def case_word(word, force):
        base = lead_re.match(word).group()
        suffix = word[len(base):].lower()
        if base.upper() in acronyms:
            return base.upper() + suffix
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())

    # Record every word as (start, end, hyphen-part index, hyphen-part count).
    records = []
    for cm in compound_re.finditer(text):
        parts = list(part_re.finditer(cm.group()))
        for j, pm in enumerate(parts):
            records.append((cm.start() + pm.start(), cm.start() + pm.end(), j, len(parts)))

    if not records:
        raise ValueError("title must contain at least one letter or digit")

    last = len(records) - 1
    pieces = []
    pos = 0
    for i, (start, end, j, n) in enumerate(records):
        after_colon = j == 0 and colon_before_re.search(text, 0, start) is not None
        force = (
            i == 0
            or i == last
            or after_colon
            or (n > 1 and j in (0, n - 1))
        )
        pieces.append(text[pos:start])
        pieces.append(case_word(text[start:end], force))
        pos = end
    pieces.append(text[pos:])
    return "".join(pieces)