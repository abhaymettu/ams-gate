def solve(x):
    """Format text as a title.

    Collapses whitespace, capitalizes the first and last word and every principal
    word, keeps small words lowercase elsewhere, applies the hyphenated-word and
    acronym rules, and preserves attached punctuation.
    """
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

    def split_token(token):
        # Return (lead, core, trail). Core starts and ends with an alphanumeric
        # character, or is empty when the token has none.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def colon_after(token):
        # True if a colon sits in the punctuation that ends this token.
        lead, core, trail = split_token(token)
        return ":" in (trail if core else lead)

    def cap_first_letter(s):
        # s is already lowercase. Uppercase it only if it starts with a letter,
        # so tokens like "3rd" stay "3rd".
        if s and s[0].isalpha():
            return s[0].upper() + s[1:]
        return s

    def format_part(part, capitalize):
        if not part:
            return part
        lowered = part.lower()
        # Acronym with a possessive suffix, e.g. "NASA's".
        for suffix in ("'s", "\u2019s"):
            if lowered.endswith(suffix) and len(part) > len(suffix):
                stem = part[:-len(suffix)]
                if stem.upper() in acronyms:
                    return stem.upper() + lowered[-len(suffix):]
        if part.upper() in acronyms:
            return part.upper()
        return cap_first_letter(lowered) if capitalize else lowered

    parsed = [split_token(t) for t in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parsed) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = parsed[i]
        if not core:
            # Punctuation-only token: keep it as written.
            out.append(token)
            continue

        # Principal: first word, last word, or word immediately after a colon.
        after_colon = ":" in lead or (i > 0 and colon_after(tokens[i - 1]))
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