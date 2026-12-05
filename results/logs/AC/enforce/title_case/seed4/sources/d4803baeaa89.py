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

    def split_punct(s):
        # Return (leading punctuation, alphanumeric core, trailing punctuation).
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def cap(w):
        # Lowercase the word; uppercase the first character only if it is a letter.
        s = w.lower()
        if s and s[0].isalpha():
            return s[0].upper() + s[1:]
        return s

    def format_word(w, capitalize):
        # w starts and ends with an alphanumeric character and contains no hyphens.
        if w.upper() in acronyms:
            return w.upper()
        # Possessive acronym, e.g. NASA's -> NASA's.
        if (len(w) > 2 and w[-2] in apostrophes and w[-1].lower() == "s"
                and w[:-2].upper() in acronyms):
            return w[:-2].upper() + w[-2] + "s"
        return cap(w) if capitalize else w.lower()

    def format_core(core, principal):
        if "-" not in core:
            capitalize = principal or core.lower() not in small_words
            return format_word(core, capitalize)
        # Hyphenated word: first and last parts are always capitalized;
        # middle parts follow the small-word rule (and the principal-position exception).
        parts = core.split("-")
        last_part = len(parts) - 1
        out_parts = []
        for j, part in enumerate(parts):
            p_lead, p_core, p_trail = split_punct(part)
            if not p_core:
                out_parts.append(part)
                continue
            if j == 0 or j == last_part:
                capitalize = True
            else:
                capitalize = principal or p_core.lower() not in small_words
            out_parts.append(p_lead + format_word(p_core, capitalize) + p_trail)
        return "-".join(out_parts)

    # Positions of words (tokens containing at least one letter or digit).
    word_idx = [i for i, t in enumerate(tokens) if split_punct(t)[1]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        lead, core, trail = split_punct(token)
        ends_colon = token.rstrip(closers).endswith(":")
        if not core:
            # Pure punctuation token: keep as-is; it does not consume the colon flag.
            out.append(token)
            after_colon = after_colon or ends_colon
            continue
        principal = i == first_word or i == last_word or after_colon
        out.append(lead + format_core(core, principal) + trail)
        after_colon = ends_colon

    return " ".join(out)