def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    # Leading punctuation, core text, trailing punctuation.
    edge = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)
    # Alphanumeric base with an optional possessive suffix ('s or ’s).
    possessive = re.compile(r"^([^\W_]+)((?:['’]s)?)$")
    # Token ends with a colon, optionally followed by other punctuation (e.g. a closing quote).
    colon_end = re.compile(r":\W*$")

    def case_core(core, force):
        """Case a core run of text that has no edge punctuation and no hyphens."""
        m = possessive.match(core)
        if m:
            base, suffix = m.group(1), m.group(2).lower()
        else:
            base, suffix = core, ""

        if base.upper() in acronyms:
            return base.upper() + suffix
        if not force and base.lower() in small_words:
            return base.lower() + suffix
        return base[0].upper() + base[1:].lower() + suffix

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    # Each whitespace token is split on hyphens; each piece is (lead, core, trail).
    parsed = []
    for tok in tokens:
        pieces = []
        for piece in tok.split("-"):
            m = edge.match(piece)
            pieces.append((m.group(1), m.group(2), m.group(3)))
        parsed.append(pieces)

    word_idx = [i for i, pieces in enumerate(parsed)
                if any(core for _, core, _ in pieces)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (tok, pieces) in enumerate(zip(tokens, parsed)):
        core_pos = [k for k, (_, core, _) in enumerate(pieces) if core]
        if not core_pos:
            # Pure punctuation token: keep as-is.
            out.append(tok)
            after_colon = bool(colon_end.search(tok))
            continue

        forced_word = i in (first_word, last_word) or after_colon
        first_c, last_c = core_pos[0], core_pos[-1]

        new_pieces = []
        for k, (lead, core, trail) in enumerate(pieces):
            if not core:
                new_pieces.append(lead + trail)
                continue
            if len(pieces) == 1:
                # Ordinary word: forced by title position or colon.
                force = forced_word
            else:
                # Hyphenated word: first and last parts always capitalized;
                # middle parts follow the small-word rule.
                force = k in (first_c, last_c)
            new_pieces.append(lead + case_core(core, force) + trail)

        out.append("-".join(new_pieces))
        after_colon = bool(colon_end.search(tok))

    return " ".join(out)