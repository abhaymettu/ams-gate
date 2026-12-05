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

    # A word is a run of Unicode letters/digits (no underscore), optionally with
    # internal apostrophes (don't, NASA's).
    word = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(word)
    # A hyphenated word is two or more words joined directly by hyphens.
    unit_re = re.compile(rf"(?P<hyph>{word}(?:-{word})+)|{word}")
    head_re = re.compile(r"[^\W_]+")
    # "Immediately after a colon": only non-word characters (spaces, quotes,
    # brackets) may sit between the colon and the word.
    colon_before_re = re.compile(r":[^\w]*\Z")

    def case_word(w, force):
        head = head_re.match(w).group()
        if head.upper() in acronyms:
            return head.upper() + w[len(head):].lower()
        lowered = w.lower()
        if not force and lowered in small_words:
            return lowered
        for i, ch in enumerate(lowered):
            if ch.isalpha():
                return lowered[:i] + ch.upper() + lowered[i + 1:]
        return lowered

    text = " ".join(x.split())
    if not re.search(r"[^\W_]", text):
        raise ValueError("title must contain at least one letter or digit")

    # Collect every word as (start, end, hyphenated, index in hyphenated word, size).
    parts = []
    for m in unit_re.finditer(text):
        if m.group("hyph") is not None:
            spans = [(m.start() + p.start(), m.start() + p.end())
                     for p in word_re.finditer(m.group("hyph"))]
            for i, (s, e) in enumerate(spans):
                parts.append((s, e, True, i, len(spans)))
        else:
            parts.append((m.start(), m.end(), False, 0, 1))

    # Rebuild the text, replacing only the words and keeping all other characters.
    last = len(parts) - 1
    out = []
    pos = 0
    for idx, (start, end, hyphenated, i, size) in enumerate(parts):
        after_colon = colon_before_re.search(text, 0, start) is not None
        force = (
            idx == 0
            or idx == last
            or after_colon
            or (hyphenated and i in (0, size - 1))
        )
        out.append(text[pos:start])
        out.append(case_word(text[start:end], force))
        pos = end
    out.append(text[pos:])
    return "".join(out)