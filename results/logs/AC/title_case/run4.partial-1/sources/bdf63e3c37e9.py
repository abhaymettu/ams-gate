def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    # Split each token into leading punctuation, core text, and trailing punctuation.
    edge = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
    # Possessive or contracted suffix on an acronym, e.g. NASA's.
    possessive = re.compile(r"^(.+?)(['\u2019]s)$", re.IGNORECASE)

    def case_part(part, force):
        if not part:
            return part
        suffix = ""
        m = possessive.match(part)
        if m and m.group(1).upper() in acronyms:
            part, suffix = m.group(1), m.group(2).lower()
        if part.upper() in acronyms:
            return part.upper() + suffix
        if not force and part.lower() in small_words:
            return part.lower() + suffix
        return part[0].upper() + part[1:].lower() + suffix

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = []
    for token in tokens:
        m = edge.match(token)
        parsed.append((m.group(1), m.group(2), m.group(3)))

    word_idx = [i for i, (_, core, _) in enumerate(parsed) if core]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not core:
            # Pure punctuation token: keep as-is. A colon sets the flag, and
            # nothing else clears it, so "Title: - word" still forces "Word".
            out.append(lead + trail)
            if ":" in lead + trail:
                after_colon = True
            continue

        parts = core.split("-")
        n = len(parts)
        if n == 1:
            forced = i in (first_word, last_word) or after_colon
            new_core = case_part(core, forced)
        else:
            # Hyphenated: first and last parts always capitalized; middle parts follow the small-word rule.
            new_core = "-".join(
                case_part(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)