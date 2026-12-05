def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    # Leading punctuation, core, trailing punctuation (underscore counts as punctuation).
    edge = re.compile(r"^([\W_]*)(.*?)([\W_]*)$", re.DOTALL)
    # One hyphen-separated piece: lead punctuation, a letter/digit run, then the rest (e.g. "'s").
    piece_re = re.compile(r"^([\W_]*)([^\W_]+)(.*)$", re.DOTALL)
    has_word = re.compile(r"[^\W_]")
    possessive = ("", "'s", "\u2019s")

    def case_piece(piece, force):
        m = piece_re.match(piece)
        if not m:
            return piece
        lead, word, rest = m.groups()
        rest = rest.lower()
        if word.upper() in acronyms and rest in possessive:
            cased = word.upper()
        elif not force and rest == "" and word.lower() in small_words:
            cased = word.lower()
        else:
            cased = word[0].upper() + word[1:].lower()
        return lead + cased + rest

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = [edge.match(tok).groups() for tok in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parsed) if has_word.search(core)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not has_word.search(core):
            # Pure punctuation token: keep as-is, track whether it ends a colon run.
            out.append(lead + core + trail)
            after_colon = ":" in (lead + core + trail)
            continue

        force = i in (first_word, last_word) or after_colon or ":" in lead
        parts = core.split("-")
        n = len(parts)
        if n == 1:
            new_core = case_piece(core, force)
        else:
            # Hyphenated: first and last parts always capitalized; inner parts follow the small-word rule.
            new_core = "-".join(
                case_piece(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )
        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)