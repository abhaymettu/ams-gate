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

    def has_word_char(s):
        return any(ch.isalnum() for ch in s)

    def split_affixes(s):
        # Separate leading and trailing non-alphanumeric characters from the core.
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def acronym_form(core):
        # Return the canonical form if core is an acronym, a plural acronym
        # (APIs, GPUs), or an acronym possessive (NASA's). Otherwise None.
        upper = core.upper()
        if upper in acronyms:
            return upper
        if upper.endswith("S") and upper[:-1] in acronyms:
            return upper
        if len(core) > 2 and core[-2] in apostrophes and core[-1] in "sS":
            base = core[:-2].upper()
            if base in acronyms:
                return base + core[-2] + "s"
        return None

    def cap_word(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def fix_piece(piece, principal, force=False):
        # Format one unhyphenated piece, keeping its attached punctuation.
        lead, core, trail = split_affixes(piece)
        if not core:
            return piece
        special = acronym_form(core)
        if special is not None:
            return lead + special + trail
        capitalize = force or principal or core.lower() not in small_words
        formatted = cap_word(core) if capitalize else core.lower()
        return lead + formatted + trail

    def fix_token(token, principal):
        lead, core, trail = split_affixes(token)
        if not core:
            return token
        if "-" in core:
            # First and last parts are always capitalized; middle parts follow
            # the small-word rule, with the same first/last/colon exception.
            parts = core.split("-")
            last_idx = len(parts) - 1
            body = "-".join(
                fix_piece(p, principal, force=(j == 0 or j == last_idx))
                for j, p in enumerate(parts)
            )
        else:
            body = fix_piece(core, principal)
        return lead + body + trail

    # Principal words: first word, last word, or word right after a colon.
    # First and last are measured over word-bearing tokens only.
    word_idx = [i for i, t in enumerate(tokens) if has_word_char(t)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first_word, last_word) or after_colon
        out.append(fix_token(token, principal))

    return " ".join(out)