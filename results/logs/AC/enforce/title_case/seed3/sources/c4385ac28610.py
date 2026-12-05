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

    # A word is a Unicode letter/digit run, optionally with internal apostrophes.
    word_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    # A compound is one or more words joined by single hyphens (e.g. state-of-the-art).
    compound_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    head_re = re.compile(r"[^\W_]+")
    # True when the text before a position ends with a colon (plus only non-word chars).
    colon_before_re = re.compile(r":\W*$")

    def cap(w, force):
        base = head_re.match(w).group()
        if base.upper() in acronyms:
            return base.upper() + w[len(base):].lower()
        lw = w.lower()
        if force or lw not in small_words:
            return lw[:1].upper() + lw[1:]
        return lw

    # Collapse all whitespace runs to single spaces.
    text = " ".join(x.split())
    matches = list(compound_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    last_c = len(matches) - 1
    out = []
    pos = 0
    for ci, m in enumerate(matches):
        out.append(text[pos:m.start()])
        parts = m.group().split("-")
        after_colon = colon_before_re.search(text, 0, m.start()) is not None
        rendered = []
        for pi, part in enumerate(parts):
            first_part = pi == 0
            last_part = pi == len(parts) - 1
            force = (
                (first_part and (ci == 0 or after_colon))
                or (last_part and ci == last_c)
                or (len(parts) > 1 and (first_part or last_part))
            )
            rendered.append(cap(part, force))
        out.append("-".join(rendered))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)