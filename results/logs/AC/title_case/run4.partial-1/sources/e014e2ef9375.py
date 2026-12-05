def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re  # noqa: F401  (kept for parity with parent; not required below)

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}

    def split_edges(token):
        """Split a token into (leading punctuation, core, trailing punctuation).
        The core runs from the first letter/digit to the last letter/digit."""
        start, end = 0, len(token)
        while start < end and not token[start].isalnum():
            start += 1
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def case_part(part, force):
        """Case one hyphen-free segment. `force` disables the small-word rule."""
        k = next((i for i, ch in enumerate(part) if ch.isalnum()), None)
        if k is None:
            return part  # no letters or digits: leave untouched
        end = k
        while end < len(part) and part[end].isalnum():
            end += 1
        run = part[k:end]          # the alphanumeric run, e.g. "NASA" in "NASA's"
        rest = part[end:]          # attached punctuation/apostrophes, e.g. "'s"
        if run.upper() in acronyms:
            return part[:k] + run.upper() + rest.lower()
        if (not force and run.lower() in small_words
                and not any(c.isalnum() for c in rest)):
            return part[:k] + run.lower() + rest
        return part[:k] + run[0].upper() + (run[1:] + rest).lower()

    # Collapse all whitespace runs to single spaces (str.split handles this).
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one word")

    parsed = [split_edges(t) for t in tokens]
    word_idx = [i for i, (_, core, _) in enumerate(parsed) if core]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parsed):
        # A colon may sit at the end of the previous token or at the start of this one.
        colon_before = after_colon or ":" in lead

        if not core:
            # Pure punctuation token: keep as-is; a colon marks the next word as post-colon.
            out.append(lead + trail)
            if ":" in lead + trail:
                after_colon = True
            continue

        parts = core.split("-")
        n = len(parts)
        if n == 1:
            forced = i in (first_word, last_word) or colon_before
            new_core = case_part(core, forced)
        else:
            # Hyphenated word: first and last parts are always capitalized.
            # Middle parts follow the small-word rule, unless the word follows a colon.
            new_core = "-".join(
                case_part(p, True if j in (0, n - 1) else colon_before)
                for j, p in enumerate(parts)
            )

        out.append(lead + new_core + trail)
        after_colon = ":" in trail

    return " ".join(out)