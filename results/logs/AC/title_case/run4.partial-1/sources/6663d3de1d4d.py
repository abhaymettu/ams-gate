def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    # Split a token into leading punctuation, core text, and trailing punctuation.
    edge = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
    # A letter or digit. Underscore counts as punctuation here.
    alnum = re.compile(r"[^\W_]")

    def case_part(part, force):
        lead, core, trail = edge.match(part).groups()
        if not alnum.search(core):
            return part

        # Handle possessives such as "NASA's".
        base, suffix = core, ""
        if len(core) > 2 and core[-2:].lower() == "'s":
            base, suffix = core[:-2], core[-2:].lower()

        if base.upper() in acronyms:
            return lead + base.upper() + suffix + trail
        if not force and core.lower() in small_words:
            return lead + core.lower() + trail

        # Capitalize the first letter or digit, lowercase the rest.
        i = alnum.search(core).start()
        return lead + core[:i] + core[i].upper() + core[i + 1:].lower() + trail

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = []
    for tok in tokens:
        lead, core, trail = edge.match(tok).groups()
        parsed.append((lead, core, trail, bool(alnum.search(core))))

    word_idx = [i for i, p in enumerate(parsed) if p[3]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    colon_pending = False  # True when the previous word token ended with a colon
    for i, (lead, core, trail, is_word) in enumerate(parsed):
        if not is_word:
            # Punctuation-only token: keep as-is. A colon marks the next word,
            # and the flag persists until a word consumes it.
            tok = lead + core + trail
            out.append(tok)
            if ":" in tok:
                colon_pending = True
            continue

        after_colon = colon_pending or ":" in lead
        is_edge = i in (first_word, last_word)

        parts = core.split("-")
        if len(parts) == 1:
            new_core = case_part(core, is_edge or after_colon)
        else:
            # Hyphenated: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            n = len(parts)
            new_core = "-".join(
                case_part(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        colon_pending = ":" in trail

    return " ".join(out)