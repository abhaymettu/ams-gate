def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")
    if not any(any(ch.isalnum() for ch in t) for t in tokens):
        raise ValueError("title must contain at least one letter or digit")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    closers = ")]}\"'\u201d\u2019"
    apostrophes = "'\u2019"

    def has_word_char(s):
        return any(ch.isalnum() for ch in s)

    def split_punct(token):
        # Split into (leading punctuation, core, trailing punctuation).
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

    def format_base(base, capitalize):
        if base.upper() in acronyms:
            return base.upper()
        if capitalize:
            return cap_first_letter(base)
        return base.lower()

    def format_piece(piece, capitalize):
        # Format one piece (a word or hyphen part), keeping attached punctuation.
        lead, core, trail = split_punct(piece)
        if not core:
            return piece
        suffix = ""
        # Possessive ('s): format the base so acronyms like NASA's stay correct.
        if len(core) >= 3 and core[-2] in apostrophes and core[-1].lower() == "s":
            core, suffix = core[:-2], core[-2:].lower()
        return lead + format_base(core, capitalize) + suffix + trail

    def format_word(token, principal):
        lead, core, trail = split_punct(token)
        if not core:
            return token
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
                    _, part_core, _ = split_punct(part)
                    capitalize = part_core.lower() not in small_words
                fixed.append(format_piece(part, capitalize))
            return lead + "-".join(fixed) + trail
        capitalize = principal or core.lower() not in small_words
        return format_piece(token, capitalize)

    # Only tokens containing letters or digits count as words for position rules.
    word_idx = [i for i, t in enumerate(tokens) if has_word_char(t)]
    first_word = word_idx[0]
    last_word = word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        if not has_word_char(token):
            # Standalone punctuation (e.g. "-" or "&") is kept unchanged.
            out.append(token)
            continue
        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i == first_word or i == last_word or after_colon
        out.append(format_word(token, principal))

    return " ".join(out)