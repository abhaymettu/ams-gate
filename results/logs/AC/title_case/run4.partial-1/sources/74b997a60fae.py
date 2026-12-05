def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}

    # Split a piece into leading punctuation, core, and trailing punctuation.
    # "Punctuation" means anything that is not a letter or digit (underscore included).
    edge = re.compile(r"^([\W_]*)(.*?)([\W_]*)$", re.DOTALL)
    # Trailing possessive/contraction "'s" on a word, e.g. "NASA's".
    possessive = re.compile(r"^(.*?)(['\u2019][sS])$")
    trailing_punct = re.compile(r"[\W_]*$")

    def case_word(core, forced):
        # core is a non-empty run that starts and ends with a letter or digit.
        base, suffix = core, ""
        m = possessive.match(core)
        if m and m.group(1):
            base, suffix = m.group(1), m.group(2).lower()

        upper = base.upper()
        if upper in acronyms:
            word = upper
        elif not forced and base.lower() in small_words:
            word = base.lower()
        else:
            word = base[:1].upper() + base[1:].lower()
        return word + suffix

    def format_piece(piece, forced):
        # Format a hyphen part that may carry its own punctuation, e.g. "(y)".
        lead, core, trail = edge.match(piece).groups()
        if not core:
            return piece
        return lead + case_word(core, forced) + trail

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
    for i, (tok, (lead, core, trail)) in enumerate(zip(tokens, parsed)):
        if not core:
            # Pure punctuation token: keep as-is.
            out.append(tok)
        else:
            # A word is "forced" (capitalized even if a small word) when it is
            # the first or last word, or it follows a colon. A hyphenated word
            # passes this status on to all of its parts.
            forced = i in (first_word, last_word) or after_colon
            parts = core.split("-")
            if len(parts) == 1:
                body = case_word(core, forced)
            else:
                last_part = len(parts) - 1
                pieces = []
                for j, p in enumerate(parts):
                    is_outer = j == 0 or j == last_part
                    pieces.append(format_piece(p, forced or is_outer))
                body = "-".join(pieces)
            out.append(lead + body + trail)

        # A colon in this token's trailing punctuation forces the next word.
        after_colon = ":" in trailing_punct.search(tok).group()

    return " ".join(out)