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
        # Separate leading punctuation, the word core, and trailing punctuation.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    pieces = [split_token(t) for t in tokens]

    # First and last *words* are the first and last tokens that have a word core,
    # so trailing standalone punctuation such as "..." or "-" is skipped.
    word_positions = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    def cap_first_letter(s):
        # Lowercase the part, then uppercase its first letter/digit.
        # Leading digits (e.g. "2nd") are left as they are.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalnum():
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

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = pieces[i]
        if not core:
            # Standalone punctuation is preserved unchanged.
            out.append(token)
            continue

        # Word immediately after a colon (ignoring closing quotes/brackets on the colon).
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first_word, last_word) or after_colon

        if "-" in core:
            # Hyphenated word: first and last non-empty parts are always capitalized;
            # other parts follow the small-word rule (unless right after a colon).
            parts = core.split("-")
            nonempty = [j for j, p in enumerate(parts) if p]
            edges = {nonempty[0], nonempty[-1]}
            fixed = []
            for j, part in enumerate(parts):
                if j in edges:
                    capitalize = True
                else:
                    capitalize = after_colon or part.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_part(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)