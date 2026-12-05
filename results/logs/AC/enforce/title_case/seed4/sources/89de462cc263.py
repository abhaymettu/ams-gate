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
    possessives = ("'s", "\u2019s")

    def split_punct(token):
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

    def format_part(part, capitalize):
        if not part:
            return part
        # Acronyms keep uppercase, with an optional trailing possessive ('s).
        base, poss = part, ""
        lower = part.lower()
        for suffix in possessives:
            if lower.endswith(suffix) and len(part) > len(suffix):
                base, poss = part[:-len(suffix)], part[-len(suffix):]
                break
        if base.upper() in acronyms:
            return base.upper() + poss.lower()
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    pieces = [split_punct(t) for t in tokens]

    # Principal positions are computed over real words, not punctuation-only tokens.
    word_positions = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, (lead, core, trail) in enumerate(pieces):
        if not core:
            # Punctuation-only token: pass through unchanged.
            out.append(tokens[i])
            continue

        # A word immediately after a colon is principal.
        after_colon = i > 0 and ":" in pieces[i - 1][2]
        principal = i == first_word or i == last_word or after_colon

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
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