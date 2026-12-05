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
        # Lowercase the word, then uppercase its first alphanumeric character if it
        # is a letter. Words whose first alphanumeric is a digit (e.g. "1st") are kept.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalnum():
                return s[:i] + ch.upper() + s[i + 1:] if ch.isalpha() else s
        return s

    def acronym_form(part):
        # Return the canonical acronym spelling for part, or None.
        # Handles possessives such as "NASA's" and plurals such as "APIs".
        for k, ch in enumerate(part):
            if ch in apostrophes:
                head = part[:k]
                if head.upper() in acronyms:
                    return head.upper() + part[k:].lower()
                return None
        up = part.upper()
        if up in acronyms:
            return up
        if up.endswith("S") and up[:-1] in acronyms:
            return up[:-1] + part[-1].lower()
        return None

    def format_part(part, capitalize):
        if not part:
            return part
        form = acronym_form(part)
        if form is not None:
            return form
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # First and last *words* are the first and last tokens containing a word
    # character, so leading or trailing punctuation-only tokens are skipped.
    word_positions = [i for i, t in enumerate(tokens) if split_affixes(t)[1]]
    if not word_positions:
        # Punctuation only: nothing to capitalize.
        return " ".join(tokens)
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = split_affixes(token)
        if not core:
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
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