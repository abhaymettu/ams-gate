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

    def case_part(part, force):
        if not part:
            return part
        if part.upper() in acronyms:
            return part.upper()
        if not force and part.lower() in small_words:
            return part.lower()
        return part[0].upper() + part[1:].lower()

    def case_apostrophe(seg, force):
        # Only the segment before an apostrophe is cased as a word, so "NASA's"
        # keeps its acronym and "don't" becomes "Don't".
        if "'" not in seg:
            return case_part(seg, force)
        head, *rest = seg.split("'")
        return "'".join([case_part(head, force)] + [r.lower() for r in rest])

    def case_core(core, force):
        parts = core.split("-")
        n = len(parts)
        if n == 1:
            return case_apostrophe(core, force)
        # Hyphenated: first and last parts are always capitalized. Inner parts
        # follow the small-word rule, and the word-level exceptions (first word,
        # last word, after a colon) also apply to them.
        return "-".join(
            case_apostrophe(p, force or j == 0 or j == n - 1)
            for j, p in enumerate(parts)
        )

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
            # Pure punctuation token: keep as-is, but track whether it is a colon.
            out.append(lead + trail)
            after_colon = ":" in (lead + trail)
            continue

        forced = i in (first_word, last_word) or after_colon
        out.append(lead + case_core(core, forced) + trail)
        after_colon = ":" in trail

    return " ".join(out)