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
    # A core is a word only if it contains a letter or digit (underscore alone does not count).
    has_alnum = re.compile(r"[^\W_]")

    def case_piece(piece, force):
        # piece contains no apostrophes or hyphens
        if not piece:
            return piece
        up = piece.upper()
        if up in acronyms:
            return up
        # Plural acronym, e.g. "APIs" or "GPUs"
        if len(up) > 1 and up[-1] == "S" and up[:-1] in acronyms:
            return up[:-1] + piece[-1].lower()
        if not force and piece.lower() in small_words:
            return piece.lower()
        return piece[0].upper() + piece[1:].lower()

    def case_word(word, force):
        # word contains no hyphens; apostrophe pieces after the first are handled separately
        pieces = word.split("'")
        out = [case_piece(pieces[0], force)]
        for p in pieces[1:]:
            out.append(case_piece(p, True) if p.upper() in acronyms else p.lower())
        return "'".join(out)

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = []
    for token in tokens:
        m = edge.match(token)
        parsed.append((m.group(1), m.group(2), m.group(3)))

    word_idx = [i for i, (_, core, _) in enumerate(parsed) if has_alnum.search(core)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not has_alnum.search(core):
            # Pure punctuation token: keep unchanged, but track a colon.
            raw = lead + core + trail
            out.append(raw)
            after_colon = ":" in raw
            continue

        forced_single = i in (first_word, last_word) or after_colon
        parts = core.split("-")
        n = len(parts)
        if n == 1:
            new_core = case_word(core, forced_single)
        else:
            # Hyphenated: first and last parts always capitalized; middle parts follow the small-word rule.
            new_core = "-".join(
                case_word(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)