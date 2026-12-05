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
    closers = ")]}\"'\u201d\u2019"
    possessives = ("'s", "\u2019s")

    def split_token(token):
        # Separate leading and trailing punctuation from the word core.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def acronym_for(part):
        upper = part.upper()
        if upper in acronyms:
            return upper
        # Allow a possessive on an acronym, e.g. "NASA's" -> "NASA's".
        for suffix in possessives:
            if upper.endswith(suffix.upper()):
                base = upper[: -len(suffix)]
                if base in acronyms:
                    return base + suffix
        return None

    def format_part(part, capitalize):
        if not part:
            return part
        acr = acronym_for(part)
        if acr is not None:
            return acr
        return cap_first_letter(part) if capitalize else part.lower()

    parts = [split_token(t) for t in tokens]
    # Principal positions are judged by real words, not punctuation-only tokens.
    word_positions = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = parts[i]
        if not core:
            out.append(token)
            continue

        # Principal: first word, last word, or word immediately after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first_word, last_word) or after_colon

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # inner parts follow the same small-word rule (principal exception included).
            pieces = core.split("-")
            n = len(pieces)
            fixed = []
            for j, piece in enumerate(pieces):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = principal or piece.lower() not in small_words
                fixed.append(format_part(piece, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_part(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)