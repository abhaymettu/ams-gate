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

    # A word: letters/digits (Unicode-aware), with internal apostrophes (don't, NASA's).
    word_pat = r"[^\W_]+(?:['’][^\W_]+)*"
    word_re = re.compile(word_pat)
    # A hyphenated compound: words joined by single hyphens (state-of-the-art).
    compound_re = re.compile(word_pat + r"(?:-" + word_pat + r")*")
    # The leading alphanumeric run of a word (NASA in NASA's).
    head_re = re.compile(r"[^\W_]+")
    # A colon followed only by non-alphanumeric characters, up to the end of the prefix.
    colon_before_re = re.compile(r":[\W_]*\Z")

    text = " ".join(x.split())
    if not word_re.search(text):
        raise ValueError("title must contain at least one letter or digit")

    # Locate every word as (start, end, edge), where edge marks the first or
    # last part of a hyphenated compound with more than one part.
    spans = []
    for cm in compound_re.finditer(text):
        parts = list(word_re.finditer(text, cm.start(), cm.end()))
        for i, pm in enumerate(parts):
            edge = len(parts) > 1 and (i == 0 or i == len(parts) - 1)
            spans.append((pm.start(), pm.end(), edge))

    def case_word(word, force):
        head = head_re.match(word).group()
        rest = word[len(head):].lower()
        upper_head = head.upper()
        if upper_head in acronyms:
            return upper_head + rest
        # Plural acronym, e.g. APIs -> API + s
        if len(head) > 1 and head[-1] in "sS" and head[:-1].upper() in acronyms:
            return head[:-1].upper() + head[-1].lower() + rest
        lowered = word.lower()
        if force or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    last = len(spans) - 1
    out = []
    pos = 0
    for idx, (start, end, edge) in enumerate(spans):
        after_colon = colon_before_re.search(text, 0, start) is not None
        force = edge or idx == 0 or idx == last or after_colon
        out.append(text[pos:start])
        out.append(case_word(text[start:end], force))
        pos = end
    out.append(text[pos:])
    return "".join(out)