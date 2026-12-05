def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    if not any(ch.isalnum() for ch in x):
        raise ValueError("title must contain at least one letter or digit")
    tokens = x.split()  # also collapses all runs of whitespace to single spaces on join

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    closers = ")]}\"'\u201d\u2019"
    possessives = ("'s", "\u2019s")

    def has_alnum(s):
        return any(ch.isalnum() for ch in s)

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def split_edges(s):
        # Split leading and trailing non-alphanumeric punctuation from the core.
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def format_core(core, capitalize):
        # core has no leading or trailing punctuation.
        for sfx in possessives:
            if len(core) > len(sfx) and core.lower().endswith(sfx):
                base = core[:-len(sfx)]
                if base.upper() in acronyms:
                    return base.upper() + sfx  # e.g. NASA's
                break
        if core.upper() in acronyms:
            return core.upper()
        return cap_first_letter(core) if capitalize else core.lower()

    def format_segment(seg, capitalize):
        # Format a piece of a word, keeping any punctuation attached to it.
        lead, core, trail = split_edges(seg)
        if not core:
            return seg
        return lead + format_core(core, capitalize) + trail

    def is_small(seg):
        return split_edges(seg)[1].lower() in small_words

    def format_token(token, principal):
        lead, core, trail = split_edges(token)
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
                    capitalize = not is_small(part)
                fixed.append(format_segment(part, capitalize))
            body = "-".join(fixed)
        else:
            capitalize = principal or core.lower() not in small_words
            body = format_core(core, capitalize)
        return lead + body + trail

    # Principal positions: first and last word (tokens containing letters/digits),
    # and the word immediately after a colon.
    word_idx = [i for i, t in enumerate(tokens) if has_alnum(t)]
    first, last = word_idx[0], word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i in (first, last) or after_colon
        out.append(format_token(token, principal))

    return " ".join(out)