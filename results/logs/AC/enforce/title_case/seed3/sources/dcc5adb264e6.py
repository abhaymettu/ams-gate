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

    # A part is a run of Unicode letters/digits, optionally with internal
    # apostrophes (ASCII ' or U+2019), e.g. don't, NASA's.
    part_pattern = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    part_re = re.compile(part_pattern)
    # A compound is one or more parts joined by single hyphens with no spaces.
    compound_re = re.compile(part_pattern + r"(?:-" + part_pattern + r")*")
    apostrophe_re = re.compile("['\u2019]")

    def case_word(word, force):
        stem = apostrophe_re.split(word, maxsplit=1)[0]
        if stem.upper() in acronyms:
            return stem.upper() + word[len(stem):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())

    # Every word in text order as (start, end, edge). `edge` is True for the
    # first and last part of a hyphenated compound with more than one part.
    words = []
    for comp in compound_re.finditer(text):
        subs = list(part_re.finditer(comp.group()))
        n = len(subs)
        for j, m in enumerate(subs):
            edge = n > 1 and j in (0, n - 1)
            words.append((comp.start() + m.start(), comp.start() + m.end(), edge))

    if not words:
        raise ValueError("title must contain at least one letter or digit")

    last = len(words) - 1
    pieces = []
    pos = 0       # end of text already copied to the output
    prev_end = 0  # end of the previous word
    for idx, (start, end, edge) in enumerate(words):
        # Text between words holds only punctuation, spaces and hyphens,
        # so a colon there means this word immediately follows one.
        after_colon = ":" in text[prev_end:start]
        force = idx == 0 or idx == last or after_colon or edge
        pieces.append(text[pos:start])
        pieces.append(case_word(text[start:end], force))
        pos = prev_end = end
    pieces.append(text[pos:])
    return "".join(pieces)