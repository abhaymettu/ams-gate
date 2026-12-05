def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")
    if not any(ch.isalnum() for ch in x):
        raise ValueError("title must contain at least one letter or digit")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    closers = ")]}\"'\u201d\u2019"
    apostrophes = "'\u2019"

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def acronym_form(core):
        # Return the canonical uppercase form if core is an acronym,
        # including possessive ('s) and plural (s) forms; otherwise None.
        upper = core.upper()
        if upper in acronyms:
            return upper
        if len(core) > 2 and core[-2] in apostrophes and core[-1] in "sS":
            stem = core[:-2]
            if stem.upper() in acronyms:
                return stem.upper() + core[-2] + "s"
        if len(core) > 1 and core[-1] in "sS" and core[:-1].upper() in acronyms:
            return core[:-1].upper() + "s"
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

    # Split each token into leading punctuation, word core, and trailing punctuation.
    pieces = []
    for token in tokens:
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        pieces.append((token[:start], token[start:end], token[end:]))

    # Principal positions are judged over word-bearing tokens only.
    word_positions = [i for i, (_, core, _) in enumerate(pieces) if core]
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    after_colon = False  # True when the preceding text ended with a colon
    for i, token in enumerate(tokens):
        lead, core, trail = pieces[i]
        if not core:
            out.append(token)
            if token.rstrip(closers).endswith(":"):
                after_colon = True
            continue

        principal = i == first_word or i == last_word or after_colon

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            subparts = core.split("-")
            n = len(subparts)
            fixed = []
            for j, part in enumerate(subparts):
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
        after_colon = token.rstrip(closers).endswith(":")

    return " ".join(out)