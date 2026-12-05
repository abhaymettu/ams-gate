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
    apostrophes = ("'", "\u2019")

    def split_affixes(token):
        # Separate leading and trailing non-alphanumeric characters from the core.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def format_core(core, capitalize):
        # core begins and ends with a letter or digit.
        # Possessive acronyms such as "NASA's" keep the acronym uppercase.
        for apos in apostrophes:
            if len(core) > 2 and core[-2] == apos and core[-1].lower() == "s":
                stem = core[:-2]
                if stem.upper() in acronyms:
                    return stem.upper() + core[-2:].lower()
        if core.upper() in acronyms:
            return core.upper()
        lowered = core.lower()
        if capitalize:
            # Uppercase only the first character; leading digits (e.g. "2nd") are left alone.
            return lowered[:1].upper() + lowered[1:]
        return lowered

    # Indices of tokens that contain at least one letter or digit.
    word_idx = [i for i, t in enumerate(tokens) if split_affixes(t)[1]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first_word, last_word) or after_colon

        lead, core, trail = split_affixes(token)
        if not core:
            # Punctuation-only token: keep unchanged.
            out.append(token)
            continue

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            last_part = len(parts) - 1
            fixed = []
            for j, part in enumerate(parts):
                p_lead, p_core, p_trail = split_affixes(part)
                if not p_core:
                    fixed.append(part)
                    continue
                if j == 0 or j == last_part:
                    capitalize = True
                else:
                    capitalize = p_core.lower() not in small_words
                fixed.append(p_lead + format_core(p_core, capitalize) + p_trail)
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_core(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)