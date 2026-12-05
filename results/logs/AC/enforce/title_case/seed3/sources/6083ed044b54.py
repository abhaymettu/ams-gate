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

    # A word is an alphanumeric run with optional internal apostrophes (don't, NASA's).
    word_pat = r"[A-Za-z0-9]+(?:['\u2019][A-Za-z0-9]+)*"
    word_re = re.compile(word_pat)
    # A compound is one or more words joined by single hyphens (state-of-the-art).
    compound_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    head_re = re.compile(r"[A-Za-z0-9]+")
    # True when only non-alphanumeric characters separate a colon from the end of the prefix.
    colon_before_re = re.compile(r":[^A-Za-z0-9]*\Z")

    def case_word(word, force):
        head = head_re.match(word).group()
        if head.upper() in acronyms:
            return head.upper() + word[len(head):].lower()
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    compounds = list(compound_re.finditer(text))
    last_compound = len(compounds) - 1

    pieces = []
    pos = 0
    for ci, m in enumerate(compounds):
        # Keep all punctuation and spacing between compounds unchanged.
        pieces.append(text[pos:m.start()])

        parts = m.group().split("-")
        n = len(parts)
        # The compound's first word is "immediately after a colon" if only
        # non-alphanumeric characters separate it from a preceding colon.
        after_colon = colon_before_re.search(text, 0, m.start()) is not None

        rebuilt = []
        for pi, part in enumerate(parts):
            first_overall = ci == 0 and pi == 0
            last_overall = ci == last_compound and pi == n - 1
            force = (
                first_overall
                or last_overall
                or (pi == 0 and after_colon)
                or (n > 1 and pi in (0, n - 1))
            )
            rebuilt.append(case_word(part, force))

        pieces.append("-".join(rebuilt))
        pos = m.end()

    pieces.append(text[pos:])
    return "".join(pieces)