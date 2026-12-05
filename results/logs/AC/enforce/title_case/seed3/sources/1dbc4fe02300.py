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

    # A word is a run of letters/digits (any script), optionally with internal
    # apostrophes (don't, NASA's). A compound is words joined by hyphens.
    word_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(word_pat)
    compound_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    apostrophe_re = re.compile(r"['\u2019]")
    # Punctuation allowed between a colon and the word it introduces.
    openers = " \t\"'([{\u201c\u2018"

    def case_word(word, force):
        head = apostrophe_re.split(word, maxsplit=1)[0]
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Collapse runs of whitespace to single spaces.
    text = " ".join(x.split())
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    # Record every word as (start, end, edge). A word is an edge if it is the
    # first or last part of a hyphenated compound.
    words = []
    for compound in compound_re.finditer(text):
        parts = list(word_re.finditer(compound.group()))
        last_part = len(parts) - 1
        for i, part in enumerate(parts):
            edge = len(parts) > 1 and (i == 0 or i == last_part)
            words.append((
                compound.start() + part.start(),
                compound.start() + part.end(),
                edge,
            ))

    # Rebuild the string, replacing only word spans so all punctuation is kept.
    last = len(words) - 1
    pieces = []
    pos = 0
    prev_end = 0
    for idx, (start, end, edge) in enumerate(words):
        gap = text[prev_end:start]
        after_colon = gap.rstrip(openers).endswith(":")
        force = idx == 0 or idx == last or after_colon or edge
        pieces.append(text[pos:start])
        pieces.append(case_word(text[start:end], force))
        pos = end
        prev_end = end
    pieces.append(text[pos:])

    return "".join(pieces)