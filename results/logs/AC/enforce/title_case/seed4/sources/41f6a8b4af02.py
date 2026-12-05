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

    def split_affixes(token):
        # Split leading/trailing non-alphanumeric punctuation from the word core.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first character if it is a letter.
        # A leading digit (e.g. "2nd") means the word is left as is.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalnum():
                if ch.isalpha():
                    return s[:i] + ch.upper() + s[i + 1:]
                return s
        return s

    def acronym_for(part):
        if part.upper() in acronyms:
            return part.upper()
        # Handle possessives such as "NASA's".
        if len(part) > 2 and part[-2:].lower() in possessives:
            stem = part[:-2]
            if stem.upper() in acronyms:
                return stem.upper() + part[-2:].lower()
        return None

    def format_part(part, capitalize):
        if not part:
            return part
        acro = acronym_for(part)
        if acro is not None:
            return acro
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    # First and last *word* positions, ignoring tokens that contain no letters or digits.
    word_positions = [i for i, t in enumerate(tokens) if any(ch.isalnum() for ch in t)]
    first_word = word_positions[0]
    last_word = word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        # Principal position: first word, last word, or word immediately after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i == first_word or i == last_word or after_colon

        lead, core, trail = split_affixes(token)
        if not core:
            out.append(token)
            continue

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word list.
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