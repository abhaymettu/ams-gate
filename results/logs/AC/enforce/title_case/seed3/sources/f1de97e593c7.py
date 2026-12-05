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
    word = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    # A compound is one or more words joined directly by hyphens (state-of-the-art).
    compound_re = re.compile(word + r"(?:-" + word + r")*")
    head_re = re.compile(r"[^\W_]+")
    # True when the text before a word ends in a colon plus only non-word characters.
    colon_before_re = re.compile(r":[\W_]*$")

    def case_part(part, force):
        head = head_re.match(part).group()
        rest = part[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        lowered = part.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    text = " ".join(x.split())
    if not re.search(r"[^\W_]", text):
        raise ValueError("title must contain at least one letter or digit")

    matches = list(compound_re.finditer(text))
    n = len(matches)
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        out.append(text[pos:m.start()])
        parts = m.group().split("-")
        single = len(parts) == 1
        last_part = len(parts) - 1
        after_colon = colon_before_re.search(text[:m.start()]) is not None
        # Title-position and after-colon rules apply to single-part words here;
        # multi-part words get their outer parts forced by the hyphen rule.
        forced_word = single and (idx == 0 or idx == n - 1 or after_colon)
        rebuilt = []
        for pi, part in enumerate(parts):
            force = forced_word or pi == 0 or pi == last_part
            rebuilt.append(case_part(part, force))
        out.append("-".join(rebuilt))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)