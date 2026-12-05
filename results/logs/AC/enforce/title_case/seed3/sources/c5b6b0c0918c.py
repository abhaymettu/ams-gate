def solve(x):
    """Return ``x`` formatted as a title using the style rules.

    Raises TypeError if ``x`` is not a str, and ValueError if it contains
    no letters or digits.
    """
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
        "of", "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })

    # A word is a run of Unicode letters/digits (underscore excluded), optionally
    # with internal apostrophes such as "don't" or "NASA's".
    word_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    # Matches when the text before a word ends with a colon followed only by
    # non-word characters, i.e. the word is "immediately after a colon".
    after_colon_re = re.compile(r":[\W_]*\Z")
    stem_re = re.compile(r"[^\W_]+")

    def case_word(word, forced):
        stem = stem_re.match(word).group()
        tail = word[len(stem):].lower()
        if stem.upper() in acronyms:
            return stem.upper() + tail
        lowered = word.lower()
        if forced or lowered not in small_words:
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Collapse all whitespace runs to single spaces and trim the ends.
    text = " ".join(x.split())
    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    # Group adjacent words joined by exactly "-" into hyphenated compounds.
    groups = []
    for m in matches:
        if groups and text[groups[-1][-1].end():m.start()] == "-":
            groups[-1].append(m)
        else:
            groups.append([m])

    # Words that are always capitalized: the first and last word of the title,
    # and the first and last part of each hyphenated compound.
    forced_starts = {matches[0].start(), matches[-1].start()}
    for g in groups:
        if len(g) > 1:
            forced_starts.add(g[0].start())
            forced_starts.add(g[-1].start())

    pieces = []
    pos = 0
    for m in matches:
        forced = (
            m.start() in forced_starts
            or after_colon_re.search(text, 0, m.start()) is not None
        )
        pieces.append(text[pos:m.start()])
        pieces.append(case_word(m.group(), forced))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)