def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()  # also collapses every run of whitespace to one separator
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    apostrophes = "'\u2019"

    def split_punct(token):
        """Return (lead, core, trail); core starts and ends with an alphanumeric character."""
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

    def format_word(word, capitalize):
        """Format a hyphen-free word that has no attached punctuation."""
        if not word:
            return word
        if word.upper() in acronyms:
            return word.upper()
        # Possessive of an acronym, e.g. "nasa's" -> "NASA's".
        if len(word) > 2 and word[-2] in apostrophes and word[-1] in "sS":
            stem = word[:-2]
            if stem.upper() in acronyms:
                return stem.upper() + word[-2] + "s"
        if capitalize:
            return cap_first_letter(word)
        return word.lower()

    # Positions of tokens that contain at least one letter or digit.
    cores = [split_punct(t)[1] for t in tokens]
    word_positions = [i for i, c in enumerate(cores) if c]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    pending_colon = False  # True when the previous text ended with a colon
    for i, token in enumerate(tokens):
        lead, core, trail = split_punct(token)
        if not core:
            # Pure punctuation: keep as-is, but remember a colon for the next word.
            pending_colon = pending_colon or ":" in token
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        principal = i == first_word or i == last_word or pending_colon
        pending_colon = ":" in trail

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule (and principal status).
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = principal or part.lower() not in small_words
                fixed.append(format_word(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_word(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)