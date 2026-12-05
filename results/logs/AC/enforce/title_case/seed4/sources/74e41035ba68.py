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
    apostrophes = "'\u2019"

    def split_affixes(token):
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
        upper = part.upper()
        if upper in acronyms:
            return upper
        # Possessive acronym, e.g. NASA's -> NASA's.
        if (len(part) > 2 and part[-2] in apostrophes and part[-1] in "sS"
                and part[:-2].upper() in acronyms):
            return part[:-2].upper() + part[-2] + "s"
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    info = [split_affixes(t) for t in tokens]
    # Only tokens containing letters or digits count as words for first/last position.
    word_positions = [i for i, (_, core, _) in enumerate(info) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word = word_positions[0]
    last_word = word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = info[i]
        if not core:
            # Pure punctuation token: keep unchanged.
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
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