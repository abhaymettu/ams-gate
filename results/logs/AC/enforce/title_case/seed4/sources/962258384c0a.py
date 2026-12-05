def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not any(ch.isalnum() for ch in x):
        raise ValueError("title must contain at least one letter or digit")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    apostrophes = "'\u2019"

    def split_edges(s):
        """Split s into (lead, core, trail); core starts and ends with an alphanumeric char."""
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def is_small(core):
        return core.lower() in small_words

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_core(core, capitalize):
        """Format an alphanumeric core that contains no hyphens or outer punctuation."""
        upper = core.upper()
        if upper in acronyms:
            return upper
        # Plural or possessive of an acronym, e.g. "APIs" or "NASA's".
        if len(core) > 2 and core[-1].lower() == "s":
            if core[-2] in apostrophes and core[:-2].upper() in acronyms:
                return core[:-2].upper() + core[-2] + "s"
            if core[:-1].upper() in acronyms:
                return core[:-1].upper() + "s"
        return cap_first_letter(core) if capitalize else core.lower()

    def format_piece(piece, capitalize):
        """Format a hyphen-free piece, leaving its attached punctuation unchanged."""
        lead, core, trail = split_edges(piece)
        if not core:
            return piece
        return lead + format_core(core, capitalize) + trail

    def ends_with_colon(token):
        # Ignore trailing closing punctuation such as ) ] } " ' or quotes.
        t = token
        while t and not t[-1].isalnum() and t[-1] != ":":
            t = t[:-1]
        return t.endswith(":")

    # Positions are counted over word tokens only, so stray punctuation
    # such as a lone dash does not count as the first or last word.
    cores = [split_edges(t)[1] for t in tokens]
    word_positions = [i for i, c in enumerate(cores) if c]
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = split_edges(token)
        if not core:
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        principal = i in (first_word, last_word) or (i > 0 and ends_with_colon(tokens[i - 1]))

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule. Each part keeps its own
            # attached punctuation, so "(nasa)-funded" becomes "(NASA)-Funded".
            parts = core.split("-")
            content = [j for j, p in enumerate(parts) if split_edges(p)[1]]
            first_part, last_part = content[0], content[-1]
            fixed = []
            for j, part in enumerate(parts):
                if j in (first_part, last_part):
                    capitalize = True
                else:
                    capitalize = not is_small(split_edges(part)[1])
                fixed.append(format_piece(part, capitalize))
            out.append(lead + "-".join(fixed) + trail)
        else:
            out.append(format_piece(token, principal or not is_small(core)))

    return " ".join(out)