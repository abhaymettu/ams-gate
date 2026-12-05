def solve(x):
    """Format text as a title, applying capitalization and small-word rules."""
    import re

    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")

    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    small_words = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
                   "of", "on", "or", "so", "the", "to", "up", "yet"}

    # A "piece" is a run of letters/digits, optionally joined by internal apostrophes
    # (e.g. "don't", "NASA's"). A "word" is one or more pieces joined by hyphens.
    piece = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(rf"{piece}(?:-{piece})*")
    # Splits a piece into its base (before any apostrophe) and the apostrophe tail.
    base_tail_re = re.compile(r"([^'\u2019]+)(.*)", re.DOTALL)
    # Matches a gap that ends in a colon followed only by non-word characters.
    colon_gap_re = re.compile(r":[\W_]*$")

    def case_piece(p, force):
        m = base_tail_re.match(p)
        base, tail = m.group(1), m.group(2)
        if base.upper() in acronyms:
            head = base.upper()
        elif not force and base.lower() in small_words:
            head = base.lower()
        else:
            head = base[0].upper() + base[1:].lower()
        return head + tail.lower()

    def case_word(w, force):
        parts = w.split("-")
        n = len(parts)
        if n == 1:
            return case_piece(w, force)
        # Hyphenated: first and last parts always capitalized; middle parts follow the small-word rule.
        return "-".join(
            case_piece(p, j == 0 or j == n - 1) for j, p in enumerate(parts)
        )

    text = " ".join(x.split())  # collapse all whitespace runs to single spaces
    if not text:
        raise ValueError("title must contain at least one word")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    last_idx = len(matches) - 1
    out = []
    pos = 0  # end of the previous word
    for i, m in enumerate(matches):
        gap = text[pos:m.start()]  # punctuation/spaces between words, kept verbatim
        after_colon = bool(colon_gap_re.search(gap))
        forced = i == 0 or i == last_idx or after_colon
        out.append(gap)
        out.append(case_word(m.group(0), forced))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)