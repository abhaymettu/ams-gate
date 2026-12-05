def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    # Split each whitespace-delimited token into leading punctuation, core, trailing punctuation.
    edge = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
    # Possessive or plural 's on an acronym, e.g. "NASA's".
    possessive = re.compile(r"^(.+?)(['\u2019]s)$", re.IGNORECASE)

    def case_word(word, force):
        # Apply acronym, small-word, and default capitalization rules to one word segment.
        if not word:
            return word
        if word.upper() in acronyms:
            return word.upper()
        m = possessive.match(word)
        if m and m.group(1).upper() in acronyms:
            return m.group(1).upper() + m.group(2).lower()
        if not force and word.lower() in small_words:
            return word.lower()
        return word[0].upper() + word[1:].lower()

    def case_core(core, forced, after_colon):
        # A colon inside a token starts a new segment that is treated as "after a colon".
        pieces = []
        for k, seg in enumerate(core.split(":")):
            if k > 0:
                pieces.append(":")
            seg_force = True if k > 0 else (forced or after_colon)
            parts = seg.split("-")
            n = len(parts)
            if n == 1:
                pieces.append(case_word(seg, seg_force))
            else:
                # Hyphenated: first and last parts are always capitalized;
                # middle parts follow the small-word rule, including first/last/after-colon forcing.
                pieces.append("-".join(
                    case_word(p, True if j in (0, n - 1) else seg_force)
                    for j, p in enumerate(parts)
                ))
        return "".join(pieces)

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = [edge.match(t).groups() for t in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parsed) if core]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not core:
            # Pure punctuation token: keep as-is and track whether it ends a colon-introduced clause.
            out.append(lead + trail)
            after_colon = ":" in (lead + trail)
            continue
        new_core = case_core(core, i in (first_word, last_word), after_colon or ":" in lead)
        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)