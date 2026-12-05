def solve(x):
    """Format text as a title.

    - Collapses runs of whitespace to single spaces.
    - Capitalizes the first and last word, every word right after a colon,
      and every other word that is not a small word.
    - Hyphenated words: first and last parts are always capitalized; middle
      parts follow the small-word rule.
    - Known acronyms are rendered uppercase, including before a possessive 's.
    - Punctuation attached to words is preserved unchanged.
    """
    import re

    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")

    text = " ".join(x.split())

    small_words = frozenset({
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    })
    acronyms = frozenset({
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
    })

    # A word is a run of letters/digits, optionally joined by single hyphens or
    # apostrophes to further such runs. Everything between words is punctuation
    # or whitespace and is left untouched.
    word_re = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
    possessive_re = re.compile(r"(.+?)(['\u2019][sS])")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    last = len(matches) - 1

    def format_piece(piece, capitalize):
        # Acronym, optionally followed by a possessive 's (e.g. "NASA's").
        m = possessive_re.fullmatch(piece)
        if m and m.group(1).upper() in acronyms:
            suffix = m.group(2)
            return m.group(1).upper() + suffix[0] + suffix[1].lower()
        if piece.upper() in acronyms:
            return piece.upper()
        lowered = piece.lower()
        if capitalize:
            # Words start with a letter or digit; uppercasing the first
            # character is a no-op for digits, so "2nd" stays "2nd".
            return lowered[:1].upper() + lowered[1:]
        return lowered

    def format_word(word, principal):
        if "-" in word:
            parts = word.split("-")
            n = len(parts)
            out = []
            for j, part in enumerate(parts):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = part.lower() not in small_words
                out.append(format_piece(part, capitalize))
            return "-".join(out)
        capitalize = principal or word.lower() not in small_words
        return format_piece(word, capitalize)

    out = []
    prev_end = 0
    for idx, m in enumerate(matches):
        gap = text[prev_end:m.start()]
        # Principal: first word, last word, or the word right after a colon.
        after_colon = ":" in gap
        principal = idx == 0 or idx == last or after_colon
        out.append(gap)
        out.append(format_word(m.group(), principal))
        prev_end = m.end()
    out.append(text[prev_end:])

    return "".join(out)