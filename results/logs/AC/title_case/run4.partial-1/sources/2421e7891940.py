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
    # A core must contain a letter or digit to count as a word.
    alnum = re.compile(r"[^\W_]")
    # Possessive suffix such as 's or ’s, so that NASA's is still recognized as NASA.
    possessive = re.compile(r"(.+?)(['\u2019][sS])", re.DOTALL)

    def case_core(core, force):
        # core has no leading/trailing punctuation and no hyphens.
        base, suffix = core, ""
        m = possessive.fullmatch(core)
        if m:
            base, suffix = m.group(1), m.group(2).lower()
        key = base.replace(".", "").upper()  # so that U.S.A matches USA
        if key in acronyms:
            return base.upper() + suffix
        if not force and base.lower() in small_words:
            return base.lower() + suffix
        return base[:1].upper() + base[1:].lower() + suffix

    def case_piece(piece, force):
        # A hyphen part may carry its own punctuation, e.g. "'known" or "(of)".
        lead, core, trail = edge.match(piece).groups()
        if not core:
            return piece
        return lead + case_core(core, force) + trail

    # Collapses all runs of whitespace.
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = []
    for token in tokens:
        lead, core, trail = edge.match(token).groups()
        parsed.append((token, lead, core, trail, bool(alnum.search(core))))

    word_idx = [i for i, p in enumerate(parsed) if p[4]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (token, lead, core, trail, is_word) in enumerate(parsed):
        if not is_word:
            # Punctuation-only token: keep as-is and track whether it ends a colon.
            out.append(token)
            after_colon = ":" in token
            continue

        parts = core.split("-")
        n = len(parts)
        if n == 1:
            forced = i in (first_word, last_word) or after_colon
            new_core = case_core(core, forced)
        else:
            # Hyphenated: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
            new_core = "-".join(
                case_piece(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)