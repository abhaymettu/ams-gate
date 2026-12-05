def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}

    # A word is letters/digits, optionally joined by apostrophes (don't, NASA's)
    # and by single hyphens (state-of-the-art). Everything else (spaces,
    # punctuation, colons) lies between words and is kept verbatim.
    word_re = re.compile(
        r"[^\W_]+(?:['’][^\W_]+)*(?:-[^\W_]+(?:['’][^\W_]+)*)*"
    )

    def case_word(word, force):
        # Acronym check uses the part before any apostrophe: NASA's -> NASA's.
        base = re.split(r"['’]", word, maxsplit=1)[0]
        if base.upper() in acronyms:
            return base.upper() + word[len(base):].lower()
        if not force and word.lower() in small_words:
            return word.lower()
        return word[0].upper() + word[1:].lower()

    # Collapse all whitespace runs to single spaces.
    s = " ".join(x.split())

    spans = list(word_re.finditer(s))
    if not spans:
        raise ValueError("title must contain at least one letter or digit")

    first, last = 0, len(spans) - 1
    pieces = []
    prev_end = 0
    for i, m in enumerate(spans):
        gap = s[prev_end:m.start()]
        # A word is "immediately after a colon" if a colon sits in the gap
        # before it (covers "Title: the", "Title:the", and "Title :the").
        after_colon = ":" in gap
        pieces.append(gap)

        word = m.group(0)
        if "-" in word:
            # Hyphenated: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
            parts = word.split("-")
            n = len(parts)
            pieces.append("-".join(
                case_word(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            ))
        else:
            force = i == first or i == last or after_colon
            pieces.append(case_word(word, force))
        prev_end = m.end()

    pieces.append(s[prev_end:])  # trailing punctuation, if any
    return "".join(pieces)