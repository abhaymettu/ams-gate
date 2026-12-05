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
    apostrophes = "'\u2019"

    def split_punct(token):
        # Return (leading punctuation, word core, trailing punctuation).
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def ends_with_colon(token):
        # True if the colon is the last word-ending punctuation in the token,
        # allowing other punctuation (quotes, brackets, dashes) after it.
        j = len(token)
        while j > 0 and not token[j - 1].isalnum() and token[j - 1] != ":":
            j -= 1
        return j > 0 and token[j - 1] == ":"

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
        upper = part.upper()
        if upper in acronyms:
            return upper
        # Possessive acronym, e.g. "NASA's" -> "NASA's".
        if len(part) > 2 and part[-2] in apostrophes and part[-1] in "sS":
            base = part[:-2].upper()
            if base in acronyms:
                return base + part[-2:].lower()
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # Split every token once, then find the first and last *word*
    # (tokens that contain at least one letter or digit), ignoring
    # standalone punctuation such as a dash.
    pieces = [split_punct(t) for t in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = pieces[i]
        if not core:
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and ends_with_colon(tokens[i - 1])
        principal = i in (first_word, last_word) or after_colon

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