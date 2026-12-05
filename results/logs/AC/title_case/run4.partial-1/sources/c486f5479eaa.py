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
    alnum = re.compile(r"[^\W_]")
    possessive_suffixes = ("'s", "\u2019s")

    def is_word(core):
        return alnum.search(core) is not None

    def acronym_form(part):
        upper = part.upper()
        if upper in acronyms:
            return upper
        # Allow possessives such as "NASA's" or "cpu's".
        lowered = part.lower()
        for suffix in possessive_suffixes:
            if lowered.endswith(suffix):
                stem = part[: len(part) - len(suffix)]
                if stem.upper() in acronyms:
                    return stem.upper() + part[len(stem):].lower()
        return None

    def case_part(part, force):
        if not part:
            return part
        acro = acronym_form(part)
        if acro is not None:
            return acro
        if not force and part.lower() in small_words:
            return part.lower()
        return part[0].upper() + part[1:].lower()

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = [edge.match(token).groups() for token in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parsed) if is_word(core)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not is_word(core):
            # Punctuation-only token: emit unchanged. A colon here still sets up the next word.
            token = lead + core + trail
            out.append(token)
            after_colon = ":" in token
            continue

        forced = after_colon or i in (first_word, last_word)
        parts = core.split("-")
        n = len(parts)
        if n == 1:
            new_core = case_part(core, forced)
        else:
            # Hyphenated: first and last parts are always capitalized;
            # middle parts follow the small-word rule on their own.
            new_core = "-".join(
                case_part(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)