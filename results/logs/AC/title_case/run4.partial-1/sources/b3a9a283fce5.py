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
    alnum = re.compile(r"[^\W_]")  # a letter or digit; underscore does not count

    def has_word(s):
        return alnum.search(s) is not None

    def acronym_form(part):
        # Accept the acronym bare or with a possessive/plural ending: NASA's, APIs, CPUs.
        for suffix in ("", "'s", "\u2019s", "s"):
            if suffix and not part.lower().endswith(suffix):
                continue
            base = part[: len(part) - len(suffix)]
            if base.isalpha() and base.upper() in acronyms:
                return base.upper() + part[len(base):].lower()
        return None

    def case_part(part, force):
        if not part:
            return part
        acr = acronym_form(part)
        if acr is not None:
            return acr
        if not force and part.lower() in small_words:
            return part.lower()
        return part[0].upper() + part[1:].lower()

    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = []
    for token in tokens:
        m = edge.match(token)
        parsed.append((m.group(1), m.group(2), m.group(3)))

    word_idx = [i for i, (_, core, _) in enumerate(parsed) if has_word(core)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        if not has_word(core):
            # Punctuation-only token: keep as-is, but track a colon for the next word.
            out.append(lead + core + trail)
            after_colon = ":" in (lead + core + trail)
            continue

        forced = i in (first_word, last_word) or after_colon
        parts = core.split("-")
        n = len(parts)
        if n == 1:
            new_core = case_part(core, forced)
        else:
            # Hyphenated: first and last parts are always capitalized;
            # inner parts follow the small-word rule.
            new_core = "-".join(
                case_part(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)