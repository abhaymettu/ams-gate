def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    import re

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
    # An acronym, optionally followed by a possessive ('s or \u2019s).
    acronym_re = re.compile(r"([A-Za-z0-9]+)((?:['\u2019][sS])?)")

    def split_edges(s):
        # Split s into (leading punctuation, alphanumeric core, trailing punctuation).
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

    def format_segment(seg, capitalize):
        # seg may carry punctuation at its edges (e.g. a piece of a hyphenated word).
        lead, core, trail = split_edges(seg)
        if not core:
            return seg
        m = acronym_re.fullmatch(core)
        if m and m.group(1).upper() in acronyms:
            return lead + m.group(1).upper() + m.group(2).lower() + trail
        if capitalize:
            return lead + cap_first_letter(core) + trail
        return lead + core.lower() + trail

    def format_word(core, principal):
        # core begins and ends with an alphanumeric character.
        if "-" not in core:
            small = core.lower() in small_words
            return format_segment(core, principal or not small)
        parts = core.split("-")
        last_part = len(parts) - 1
        fixed = []
        for j, part in enumerate(parts):
            if j == 0 or j == last_part:
                capitalize = True
            else:
                # Inside a hyphenated word, the small-word rule applies to middle parts.
                capitalize = split_edges(part)[1].lower() not in small_words
            fixed.append(format_segment(part, capitalize))
        return "-".join(fixed)

    has_content = [any(ch.isalnum() for ch in t) for t in tokens]
    first = has_content.index(True)
    last = len(tokens) - 1 - has_content[::-1].index(True)

    out = []
    for i, token in enumerate(tokens):
        if not has_content[i]:
            out.append(token)
            continue
        # Principal position: first word, last word, or word right after a colon.
        after_colon = i > 0 and tokens[i - 1].rstrip(closers).endswith(":")
        principal = i == first or i == last or after_colon
        # Preserve attached punctuation unchanged.
        lead, core, trail = split_edges(token)
        out.append(lead + format_word(core, principal) + trail)

    return " ".join(out)