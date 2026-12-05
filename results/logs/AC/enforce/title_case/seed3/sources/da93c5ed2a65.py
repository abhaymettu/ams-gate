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

    # A word part: Unicode letters/digits, with internal apostrophes (don't, NASA's).
    part_pattern = "[^\\W_]+(?:['\u2019][^\\W_]+)*"
    part_re = re.compile(part_pattern)
    # A compound: word parts joined by hyphens (state-of-the-art).
    compound_re = re.compile(part_pattern + "(?:-" + part_pattern + ")*")
    base_re = re.compile(r"[^\W_]+")
    # The gap before a word ends in a colon plus only non-word characters.
    after_colon_re = re.compile(r":[\W_]*$")

    def case_part(part, force):
        base = base_re.match(part).group()
        rest = part[len(base):].lower()
        if base.upper() in acronyms:
            return base.upper() + rest
        lowered = part.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    compounds = list(compound_re.finditer(text))
    if not compounds:
        raise ValueError("title must contain at least one letter or digit")

    out = []
    pos = 0
    last = len(compounds) - 1
    for i, m in enumerate(compounds):
        gap = text[pos:m.start()]
        out.append(gap)

        word = m.group()
        parts = list(part_re.finditer(word))
        n = len(parts)
        title_force = i == 0 or i == last or after_colon_re.search(gap) is not None

        pieces = []
        cpos = 0
        for j, pm in enumerate(parts):
            # Hyphenated words: first and last part are always capitalized.
            # Whole-title first/last words and words after a colon are capitalized too.
            force = (n > 1 and j in (0, n - 1)) or (j == 0 and title_force)
            pieces.append(word[cpos:pm.start()])
            pieces.append(case_part(pm.group(), force))
            cpos = pm.end()
        pieces.append(word[cpos:])
        out.append("".join(pieces))
        pos = m.end()

    out.append(text[pos:])
    return "".join(out)