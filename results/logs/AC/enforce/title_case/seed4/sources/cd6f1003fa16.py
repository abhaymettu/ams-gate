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

    def has_alnum(s):
        return any(ch.isalnum() for ch in s)

    def split_affixes(s):
        # Split into (leading punctuation, core, trailing punctuation).
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_core(core, capitalize):
        # core is non-empty and contains no leading/trailing punctuation.
        if core.upper() in acronyms:
            return core.upper()
        return cap_first_letter(core) if capitalize else core.lower()

    def follows_colon(i):
        # True if the nearest preceding token containing a word ends in a colon,
        # skipping over punctuation-only tokens such as a lone dash.
        j = i - 1
        while j >= 0:
            t = tokens[j]
            if t.rstrip(closers).endswith(":"):
                return True
            if has_alnum(t):
                return False
            j -= 1
        return False

    pieces = [split_affixes(t) for t in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(pieces) if core]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    for i, (lead, core, trail) in enumerate(pieces):
        if not core:
            # Punctuation-only token: keep it unchanged.
            out.append(tokens[i])
            continue

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                p_lead, p_core, p_trail = split_affixes(part)
                if not p_core:
                    fixed.append(part)
                    continue
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = p_core.lower() not in small_words
                fixed.append(p_lead + format_core(p_core, capitalize) + p_trail)
            core_out = "-".join(fixed)
        else:
            principal = i == first_word or i == last_word or follows_colon(i)
            capitalize = principal or core.lower() not in small_words
            core_out = format_core(core, capitalize)

        out.append(lead + core_out + trail)

    return " ".join(out)