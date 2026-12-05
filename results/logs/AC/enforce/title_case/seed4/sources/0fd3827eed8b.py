def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    possessive_marks = ("'s", "\u2019s")

    def split_token(token):
        # Return (leading punctuation, word core, trailing punctuation).
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def trailing_punct(token):
        # Return the run of non-alphanumeric characters at the end of the token.
        end = len(token)
        while end > 0 and not token[end - 1].isalnum():
            end -= 1
        return token[end:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase it only if it starts with a letter.
        s = s.lower()
        if s and s[0].isalpha():
            return s[0].upper() + s[1:]
        return s

    def format_part(part, capitalize):
        if not part:
            return part
        if part.upper() in acronyms:
            return part.upper()
        # Acronym with a possessive suffix, e.g. NASA's -> NASA's.
        for mark in possessive_marks:
            if part.lower().endswith(mark) and len(part) > len(mark):
                stem = part[:-len(mark)]
                if stem.upper() in acronyms:
                    return stem.upper() + part[-len(mark):].lower()
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # First and last positions refer to words, not punctuation-only tokens.
    word_positions = [i for i, t in enumerate(tokens) if split_token(t)[1]]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        # Split off attached punctuation so it is preserved unchanged.
        lead, core, trail = split_token(token)
        if not core:
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and ":" in trailing_punct(tokens[i - 1])
        principal = i == first_word or i == last_word or after_colon

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = part.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_part(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)