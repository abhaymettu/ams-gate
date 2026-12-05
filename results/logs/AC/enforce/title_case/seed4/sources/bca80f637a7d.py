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

    def has_word_char(token):
        return any(ch.isalnum() for ch in token)

    def trailing_punct(token):
        # Return the run of non-alphanumeric characters at the end of a token.
        j = len(token)
        while j > 0 and not token[j - 1].isalnum():
            j -= 1
        return token[j:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_part(part, capitalize):
        if not part:
            return part
        if part.upper() in acronyms:
            return part.upper()
        # Acronym with a possessive 's, e.g. "NASA's".
        for suffix in ("'s", "\u2019s"):
            stem = part[:-len(suffix)]
            if part.lower().endswith(suffix) and stem and stem.upper() in acronyms:
                return stem.upper() + part[-len(suffix):].lower()
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # Only tokens containing a letter or digit can be the first or last word.
    word_positions = [i for i, t in enumerate(tokens) if has_word_char(t)]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        if not has_word_char(token):
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and ":" in trailing_punct(tokens[i - 1])
        principal = i == first_word or i == last_word or after_colon

        # Split off attached punctuation so it is preserved unchanged.
        start = 0
        while not token[start].isalnum():
            start += 1
        end = len(token)
        while not token[end - 1].isalnum():
            end -= 1
        lead, core, trail = token[:start], token[start:end], token[end:]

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