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

    def split_token(token):
        # Return (leading punctuation, word core, trailing punctuation).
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
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # Principal positions are judged among words only; punctuation-only tokens are skipped.
    word_idx = [i for i, t in enumerate(tokens) if split_token(t)[1]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        lead, core, trail = split_token(token)
        if not core:
            # Punctuation-only token: keep it unchanged. A trailing colon makes the next word principal.
            if token.rstrip(closers).endswith(":"):
                after_colon = True
            out.append(token)
            continue

        principal = i == first_word or i == last_word or after_colon
        after_colon = token.rstrip(closers).endswith(":")

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized.
            # A principal hyphenated word capitalizes all parts; otherwise middle
            # parts follow the small-word rule.
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                edge = j == 0 or j == n - 1
                capitalize = edge or principal or part.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_part(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)