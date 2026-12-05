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

    apostrophe = "['\u2019]"
    apostrophe_re = re.compile(apostrophe)
    # A word is a run of Unicode letters/digits with optional internal apostrophes
    # (don't, NASA's). A hyphen group is one or more words joined by single hyphens
    # (state-of-the-art). Everything else (spaces, colons, quotes, slashes) is kept as-is.
    word = rf"[^\W_]+(?:{apostrophe}[^\W_]+)*"
    group_re = re.compile(rf"{word}(?:-{word})*")

    def case_word(w, force):
        base = apostrophe_re.split(w, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + w[len(base):].lower()
        lowered = w.lower()
        if not force and lowered in small_words:
            return lowered
        return lowered[:1].upper() + lowered[1:]

    text = " ".join(x.split())
    groups = list(group_re.finditer(text))
    if not groups:
        raise ValueError("title must contain at least one letter or digit")

    # The title's first word is the first part of the first group, and its last
    # word is the last part of the last group. A word right after a colon is always
    # the first part of its group. The hyphen rule forces all of these, so no
    # separate colon scan is needed.
    out = []
    pos = 0
    for m in groups:
        out.append(text[pos:m.start()])
        parts = m.group().split("-")
        last_part = len(parts) - 1
        for j, part in enumerate(parts):
            if j:
                out.append("-")
            out.append(case_word(part, force=(j == 0 or j == last_part)))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)