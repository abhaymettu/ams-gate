import re


def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Whitespace is collapsed to single spaces. The first and last words and all
    principal words are capitalized. Small words stay lowercase unless they are
    first, last, or directly follow a colon. In a hyphenated word, the first and
    last parts are capitalized, and the small-word rule applies to the parts in
    between. Listed acronyms are always uppercase. Attached punctuation is kept.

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
    # A word is an alphanumeric run, optionally with internal apostrophes (don't, NASA's).
    word_re = re.compile(r"[A-Za-z0-9]+(?:['\u2019][A-Za-z0-9]+)*")
    apostrophe_re = re.compile(r"['\u2019]")
    # The gap before a word ends in a colon followed only by non-alphanumeric characters.
    colon_gap_re = re.compile(r":[^A-Za-z0-9]*$")

    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def case_word(word, force):
        lowered = word.lower()
        base = apostrophe_re.split(word, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + lowered[len(base):]
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    n = len(matches)
    out = []
    pos = 0
    for i, m in enumerate(matches):
        prev_end = matches[i - 1].end() if i else 0
        gap_before = text[prev_end:m.start()]

        # Words joined by exactly one hyphen form one hyphenated word.
        linked_prev = i > 0 and gap_before == "-"
        linked_next = i + 1 < n and text[m.end():matches[i + 1].start()] == "-"
        hyphen_edge = linked_prev != linked_next  # first or last part of a hyphenated word

        after_colon = i > 0 and colon_gap_re.search(gap_before) is not None
        force = i == 0 or i == n - 1 or after_colon or hyphen_edge

        out.append(text[pos:m.start()])
        out.append(case_word(m.group(), force))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)