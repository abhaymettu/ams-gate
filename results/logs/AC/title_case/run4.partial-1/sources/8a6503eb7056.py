def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}

    # A word is a run of letters/digits, optionally joined by single hyphens or apostrophes.
    # Punctuation outside these matches is left untouched, so it is preserved.
    word_re = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
    # True when a colon precedes the match, with only non-word characters in between.
    after_colon_re = re.compile(r":[^\w]*$")

    def case_word(part, force):
        if not part:
            return part
        # Apostrophe suffixes (e.g. "NASA's") are kept; only the base is checked for acronyms.
        base = re.split(r"['\u2019]", part, maxsplit=1)[0]
        rest = part[len(base):]
        if base.upper() in acronyms:
            return base.upper() + rest.lower()
        if not force and not rest and part.lower() in small_words:
            return part.lower()
        return part[0].upper() + part[1:].lower()

    # Collapse all whitespace runs to single spaces.
    s = " ".join(x.split())
    if not s:
        raise ValueError("title must contain at least one word")

    matches = list(word_re.finditer(s))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    first_idx = 0
    last_idx = len(matches) - 1
    pieces = []
    last_end = 0

    for i, m in enumerate(matches):
        pieces.append(s[last_end:m.start()])

        forced = (
            i == first_idx
            or i == last_idx
            or after_colon_re.search(s[:m.start()]) is not None
        )

        parts = m.group(0).split("-")
        n = len(parts)
        cased = []
        for j, p in enumerate(parts):
            if n == 1:
                force = forced
            elif j == 0 or j == n - 1:
                # In a hyphenated word, the first and last parts are always capitalized.
                force = True
            else:
                # Middle parts follow the small-word rule, using the word's position.
                force = forced
            cased.append(case_word(p, force))

        pieces.append("-".join(cased))
        last_end = m.end()

    pieces.append(s[last_end:])
    return "".join(pieces)