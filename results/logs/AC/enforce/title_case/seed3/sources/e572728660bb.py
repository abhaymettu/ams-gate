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

    # Unicode-aware runs of letters/digits; an apostrophe may join runs (don't, NASA's).
    word = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    part_re = re.compile(word)
    # A compound is one or more words joined by single hyphens (state-of-the-art).
    compound_re = re.compile(word + r"(?:-" + word + r")*")
    head_re = re.compile(r"[^\W_]+")

    def case_word(w, force):
        head = head_re.match(w).group()
        rest = w[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = w.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Collapse whitespace to single spaces.
    text = " ".join(x.split())

    # Record every word as (start, end, parts_in_compound, part_index, after_colon).
    entries = []
    prev_end = 0
    for cm in compound_re.finditer(text):
        # Text between the previous compound and this one holds no letters or digits.
        after_colon = ":" in text[prev_end:cm.start()]
        prev_end = cm.end()
        pieces = list(part_re.finditer(cm.group()))
        n = len(pieces)
        for pi, pm in enumerate(pieces):
            entries.append((
                cm.start() + pm.start(),
                cm.start() + pm.end(),
                n,
                pi,
                pi == 0 and after_colon,
            ))

    if not entries:
        raise ValueError("title must contain at least one letter or digit")

    # Rebuild the text, replacing only word spans so all punctuation is kept.
    last = len(entries) - 1
    out = []
    pos = 0
    for idx, (start, end, n, pi, after_colon) in enumerate(entries):
        # First/last part of a hyphenated word is always capitalized.
        edge = n > 1 and pi in (0, n - 1)
        force = idx == 0 or idx == last or after_colon or edge
        out.append(text[pos:start])
        out.append(case_word(text[start:end], force))
        pos = end
    out.append(text[pos:])
    return "".join(out)