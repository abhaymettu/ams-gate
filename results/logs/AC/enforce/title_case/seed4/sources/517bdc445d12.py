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
        # Return (leading punctuation, core, trailing punctuation).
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
        if part.upper() in acronyms:
            return part.upper()
        # Acronym followed by a possessive, e.g. "NASA's".
        for mark in possessives:
            n = len(mark)
            if len(part) > n and part[-n:].lower() == mark and part[:-n].upper() in acronyms:
                return part[:-n].upper() + mark
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # Words are tokens with at least one letter or digit after stripping edge punctuation.
    words = [split_punct(t) for t in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(words) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    # First and last *words* are principal, even if surrounded by punctuation-only tokens.
    edge_positions = {word_positions[0], word_positions[-1]}

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        lead, core, trail = words[i]
        if not core:
            # Punctuation-only token: keep unchanged; a colon here makes the next word principal.
            out.append(token)
            if ":" in token:
                after_colon = True
            continue

        principal = i in edge_positions or after_colon
        # A colon attached to this word makes the next word principal.
        after_colon = ":" in trail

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