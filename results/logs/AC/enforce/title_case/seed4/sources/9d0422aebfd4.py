def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word, and any word right after a colon, are principal
      words and are always capitalized.
    - Other small words stay lowercase.
    - In hyphenated words, the first and last parts are capitalized, and the
      small-word rule applies to the middle parts.
    - Listed acronyms are rendered uppercase.
    - Attached punctuation is preserved unchanged.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")
    if not any(ch.isalnum() for tok in tokens for ch in tok):
        raise ValueError("title must contain at least one letter or digit")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    closers = ")]}\"'\u201d\u2019"

    def has_word(tok):
        return any(ch.isalnum() for ch in tok)

    def format_piece(piece, edge, principal):
        # Split off leading and trailing punctuation so it is preserved unchanged.
        start = 0
        while start < len(piece) and not piece[start].isalnum():
            start += 1
        end = len(piece)
        while end > start and not piece[end - 1].isalnum():
            end -= 1
        lead, core, trail = piece[:start], piece[start:end], piece[end:]
        if not core:
            return piece

        if core.upper() in acronyms:
            body = core.upper()
        else:
            capitalize = principal or edge or core.lower() not in small_words
            if capitalize:
                # Uppercase the first character (a digit stays a digit), lowercase the rest.
                body = core[0].upper() + core[1:].lower()
            else:
                body = core.lower()
        return lead + body + trail

    # Principal words are the first and last words, judged by content
    # (tokens that are only punctuation do not count).
    word_idx = [i for i, tok in enumerate(tokens) if has_word(tok)]
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first_word, last_word) or after_colon

        parts = token.split("-")
        n = len(parts)
        fixed = []
        for j, part in enumerate(parts):
            # In a hyphenated word, the first and last parts are always capitalized.
            edge = n > 1 and (j == 0 or j == n - 1)
            fixed.append(format_piece(part, edge, principal))
        out.append("-".join(fixed))

    return " ".join(out)