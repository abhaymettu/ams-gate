def solve(x):
    """Format a title: collapse whitespace and apply the title-case style rules."""
    import re

    # Validate input.
    if not isinstance(x, str):
        raise TypeError("title must be a str")
    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    # A word is a run of letters/digits, optionally joined by hyphens or apostrophes.
    # Punctuation attached to a word (commas, parentheses, colons) is not matched,
    # so it is left in place.
    word_re = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")
    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {
        w.lower(): w
        for w in ("NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL",
                  "GPU", "CPU", "USA", "NATO")
    }

    def cap(s):
        return s[:1].upper() + s[1:].lower()

    def format_part(part, capitalize):
        lower = part.lower()
        if lower in acronyms:
            return acronyms[lower]
        if not capitalize and lower in small_words:
            return lower
        return cap(part)

    def format_word(core, forced):
        if "-" in core:
            # Hyphenated: first and last parts are always capitalized;
            # interior parts follow the small-word rule.
            parts = core.split("-")
            last = len(parts) - 1
            return "-".join(
                format_part(p, forced if j == 0 else (j == last))
                for j, p in enumerate(parts)
            )
        return format_part(core, forced)

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one word")

    last_index = len(matches) - 1
    pieces = []
    pos = 0
    for i, m in enumerate(matches):
        pieces.append(text[pos:m.start()])
        # A word is forced to capitalize if it is first, last, or directly after a colon.
        after_colon = text[:m.start()].rstrip().endswith(":")
        forced = i == 0 or i == last_index or after_colon
        pieces.append(format_word(m.group(0), forced))
        pos = m.end()
    pieces.append(text[pos:])

    return "".join(pieces)