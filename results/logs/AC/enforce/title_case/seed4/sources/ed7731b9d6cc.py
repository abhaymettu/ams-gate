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
        # Separate leading and trailing non-alphanumeric punctuation from the word core.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def format_core(core, capitalize):
        # Possessive of an acronym, e.g. "NASA's" -> "NASA's".
        if len(core) > 2 and core[-2] in apostrophes and core[-1] in "sS":
            base = core[:-2]
            if base.upper() in acronyms:
                return base.upper() + core[-2:]
        if core.upper() in acronyms:
            return core.upper()
        lowered = core.lower()
        if not capitalize:
            return lowered
        # Uppercase the first alphabetic character of the word.
        for i, ch in enumerate(lowered):
            if ch.isalpha():
                return lowered[:i] + ch.upper() + lowered[i + 1:]
        return lowered

    def format_hyphenated(core, principal):
        parts = core.split("-")
        n = len(parts)
        out = []
        for j, part in enumerate(parts):
            lead, inner, trail = split_affixes(part)
            if not inner:
                out.append(part)
                continue
            if j == 0 or j == n - 1:
                # First and last parts are always capitalized.
                capitalize = True
            else:
                # Middle parts follow the small-word rule, with the same
                # principal-position exception as whole words.
                capitalize = principal or inner.lower() not in small_words
            out.append(lead + format_core(inner, capitalize) + trail)
        return "-".join(out)

    # Positions of words that contain at least one letter or digit.
    word_idx = [i for i, t in enumerate(tokens) if split_affixes(t)[1]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first, last = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        lead, core, trail = split_affixes(token)
        if not core:
            # Punctuation-only token: keep it, but it can still introduce a colon context.
            out.append(token)
            if token.rstrip(closers).endswith(":"):
                after_colon = True
            continue

        # Principal: first word, last word, or word immediately after a colon.
        principal = i == first or i == last or after_colon

        if "-" in core:
            core_out = format_hyphenated(core, principal)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_core(core, capitalize)

        out.append(lead + core_out + trail)
        after_colon = token.rstrip(closers).endswith(":")

    return " ".join(out)