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

    # A word is a run of Unicode letters/digits, optionally with internal
    # apostrophes (don't, NASA's). Hyphens and punctuation are never part of it.
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    apostrophe_re = re.compile(r"['\u2019]")

    text = " ".join(x.split())
    if not re.search(r"[^\W_]", text):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(word_re.finditer(text))
    last = len(matches) - 1

    def gap_before(i):
        return text[matches[i - 1].end():matches[i].start()]

    def case_word(word, force):
        base = apostrophe_re.split(word, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + word[len(base):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    pieces = []
    prev_end = 0
    for i, m in enumerate(matches):
        # Adjacent words joined by exactly "-" form one hyphenated compound.
        hyph_before = i > 0 and gap_before(i) == "-"
        hyph_after = i < last and text[m.end():matches[i + 1].start()] == "-"
        # A colon in the gap before this word means it immediately follows a colon.
        after_colon = i > 0 and ":" in gap_before(i)
        # First and last parts of a compound are always capitalized.
        compound_edge = (hyph_after and not hyph_before) or (hyph_before and not hyph_after)
        force = i == 0 or i == last or after_colon or compound_edge

        pieces.append(text[prev_end:m.start()])
        pieces.append(case_word(m.group(), force))
        prev_end = m.end()
    pieces.append(text[prev_end:])

    return "".join(pieces)