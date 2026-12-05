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

    def split_affixes(s):
        # Separate leading/trailing non-alphanumeric characters from the core.
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        # A leading digit (e.g. "2nd", "3d") is left lowercase so "2nd" is not "2Nd".
        s = s.lower()
        if s[:1].isdigit():
            return s
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_part(part, capitalize):
        # Format one piece of text, keeping attached punctuation unchanged.
        lead, core, trail = split_affixes(part)
        if not core:
            return part
        upper = core.upper()
        if upper in acronyms:
            core_out = upper
        elif core.lower().endswith(possessives) and core[:-2].upper() in acronyms:
            # Acronym with a possessive ending: NASA's, API's.
            core_out = core[:-2].upper() + core[-2:].lower()
        elif capitalize:
            core_out = cap_first_letter(core)
        else:
            core_out = core.lower()
        return lead + core_out + trail

    def is_word(token):
        return any(ch.isalnum() for ch in token)

    # Principal positions are based on tokens that contain a letter or digit,
    # so stray punctuation tokens such as "—" do not hide the real first/last word.
    word_positions = [i for i, token in enumerate(tokens) if is_word(token)]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first, last) or after_colon

        lead, core, trail = split_affixes(token)
        if not core:
            out.append(token)
            continue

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
                    capitalize = split_affixes(part)[1].lower() not in small_words
                fixed.append(format_part(part, capitalize))
            out.append(lead + "-".join(fixed) + trail)
        else:
            capitalize = principal or core.lower() not in small_words
            out.append(format_part(token, capitalize))

    return " ".join(out)