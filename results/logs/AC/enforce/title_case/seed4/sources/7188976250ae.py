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

    def split_affixes(token):
        # Separate leading and trailing punctuation from the word core.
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
        if not word:
            return word
        if word.upper() in acronyms:
            return word.upper()
        # Handle possessives/contractions of acronyms, e.g. NASA's -> NASA's.
        idx = next((i for i, ch in enumerate(word) if ch in apostrophes), -1)
        if idx > 0 and word[:idx].upper() in acronyms:
            return word[:idx].upper() + word[idx:].lower()
        return cap_first_letter(word) if capitalize else word.lower()

    # Principal words are decided among tokens that actually contain words,
    # so trailing punctuation-only tokens do not affect first/last position.
    word_positions = [i for i, t in enumerate(tokens) if any(ch.isalnum() for ch in t)]
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = split_affixes(token)
        if not core:
            out.append(token)
            continue

        # Principal: first word, last word, or word immediately after a colon.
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
                fixed.append(format_word(part, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_word(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)