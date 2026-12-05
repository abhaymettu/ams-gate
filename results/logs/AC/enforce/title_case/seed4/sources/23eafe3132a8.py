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

    def core_bounds(token):
        # Return (start, end) of the span that starts and ends on an alphanumeric character.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return start, end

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
        # Possessive acronym such as NASA's or CIA's.
        if (len(part) > 2 and part[-1] in "sS" and part[-2] in apostrophes
                and part[:-2].upper() in acronyms):
            return part[:-2].upper() + part[-2:].lower()
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # Positions of tokens that contain at least one alphanumeric character.
    word_idx = [i for i, t in enumerate(tokens) if core_bounds(t)[0] < core_bounds(t)[1]]
    first_word = word_idx[0] if word_idx else None
    last_word = word_idx[-1] if word_idx else None

    out = []
    prev_word_ends_colon = False  # Whether the nearest preceding word token ends with a colon.
    for i, token in enumerate(tokens):
        start, end = core_bounds(token)
        if start == end:
            # Pure punctuation token: keep as is.
            out.append(token)
            continue

        lead, core, trail = token[:start], token[start:end], token[end:]

        # Principal position: first word, last word, or word right after a colon.
        principal = i == first_word or i == last_word or prev_word_ends_colon
        prev_word_ends_colon = token.rstrip(closers).endswith(":")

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