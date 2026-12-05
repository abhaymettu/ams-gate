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
    possessive_suffixes = ("'s", "\u2019s")

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def acronym_form(core):
        # Return the uppercase acronym form if core is an acronym, including
        # plural ("APIs") and possessive ("NASA's") forms; otherwise None.
        upper = core.upper()
        if upper in acronyms:
            return upper
        lower = core.lower()
        for suffix in possessive_suffixes:
            if lower.endswith(suffix):
                stem = core[:-len(suffix)]
                if stem.upper() in acronyms:
                    return stem.upper() + core[-len(suffix):].lower()
        if lower.endswith("s"):
            stem = core[:-1]
            if stem.upper() in acronyms:
                return stem.upper() + core[-1].lower()
        return None

    def format_part(part, capitalize):
        if not part:
            return part
        acr = acronym_form(part)
        if acr is not None:
            return acr
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    last = len(tokens) - 1
    out = []
    for i, token in enumerate(tokens):
        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i == 0 or i == last or after_colon

        # Split off attached punctuation so it is preserved unchanged.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        lead, core, trail = token[:start], token[start:end], token[end:]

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
                    capitalize = part.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_part(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)