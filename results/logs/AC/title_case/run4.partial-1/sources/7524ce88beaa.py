def solve(x):
    """Format text as a title: collapse whitespace, apply capitalization and
    small-word rules, uppercase known acronyms, and keep punctuation in place."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}
    apostrophes = "'’"

    # A word is a run of letters/digits, optionally joined by internal
    # apostrophes or hyphens. Text between words (spaces and punctuation)
    # is copied through unchanged, so attached punctuation is preserved.
    word_re = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")

    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def case_piece(piece, forced):
        # Split off an apostrophe suffix so "NASA's" and "don't" are handled.
        cut = next((k for k, ch in enumerate(piece) if ch in apostrophes), len(piece))
        head, suffix = piece[:cut], piece[cut:].lower()
        if head.upper() in acronyms:
            return head.upper() + suffix
        if not forced and not suffix and head.lower() in small_words:
            return head.lower()
        return head[:1].upper() + head[1:].lower() + suffix

    first, last = 0, len(matches) - 1
    out = []
    pos = 0
    for idx, m in enumerate(matches):
        gap = text[pos:m.start()]
        out.append(gap)
        # Forced capitalization: first word, last word, or word after a colon.
        forced = idx in (first, last) or ":" in gap
        pieces = m.group(0).split("-")
        last_piece = len(pieces) - 1
        cased = []
        for j, p in enumerate(pieces):
            # In a hyphenated word, the first and last parts are always capitalized.
            edge_part = len(pieces) > 1 and j in (0, last_piece)
            cased.append(case_piece(p, forced or edge_part))
        out.append("-".join(cased))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)