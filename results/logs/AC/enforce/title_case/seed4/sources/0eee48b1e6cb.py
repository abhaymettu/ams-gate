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

    # A "word" is a token containing at least one letter or digit.
    # Punctuation-only tokens (e.g. "--", "&", ".") are never first/last words.
    word_idx = [i for i, t in enumerate(tokens) if any(ch.isalnum() for ch in t)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    def ends_with_colon(token):
        # Ignore trailing punctuation (quotes, brackets, dashes) and check for a colon.
        s = token
        while s and not s[-1].isalnum() and s[-1] != ":":
            s = s[:-1]
        return s.endswith(":")

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_word(word, capitalize):
        # `word` has no leading/trailing punctuation; internal punctuation is kept.
        lower = word.lower()
        # Acronym with possessive suffix, e.g. "NASA's" -> "NASA's".
        for sfx in ("'s", "\u2019s"):
            if lower.endswith(sfx) and len(word) > len(sfx):
                stem = word[:-len(sfx)]
                if stem.upper() in acronyms:
                    return stem.upper() + word[-len(sfx):].lower()
        if word.upper() in acronyms:
            return word.upper()
        if capitalize:
            return cap_first_letter(word)
        return lower

    out = []
    for i, token in enumerate(tokens):
        # Principal position: first word, last word, or word right after a colon.
        principal = (
            i == first_word
            or i == last_word
            or (i > 0 and ends_with_colon(tokens[i - 1]))
        )

        # Split off attached punctuation so it is preserved unchanged.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        lead, core, trail = token[:start], token[start:end], token[end:]

        if not core:
            out.append(token)
            continue

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                if not part:
                    fixed.append(part)
                    continue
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