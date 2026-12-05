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
        # Split a token into (leading punctuation, word core, trailing punctuation).
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def cap_first_letter(s):
        # Lowercase the text, then uppercase its first alphabetic character.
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
        # Handle possessives and contractions (NASA's, don't): format the head,
        # keep the apostrophe, and lowercase the suffix.
        head, sep, tail = word.partition("'")
        if sep:
            return format_word(head, capitalize) + sep + tail.lower()
        return cap_first_letter(word) if capitalize else word.lower()

    # Positions of tokens that contain at least one letter or digit.
    parts = [split_token(t) for t in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = parts[i]
        if not core:
            # Punctuation-only token: keep it unchanged.
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i == first_word or i == last_word or after_colon

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            pieces = core.split("-")
            n = len(pieces)
            fixed = []
            for j, piece in enumerate(pieces):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = piece.lower() not in small_words
                fixed.append(format_word(piece, capitalize))
            core_out = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            core_out = format_word(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)