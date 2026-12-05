def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    import re

    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()  # also collapses all runs of whitespace
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}

    def split_edges(s):
        # Split leading/trailing non-alphanumeric punctuation from the word core.
        start = 0
        while start < len(s) and not s[start].isalnum():
            start += 1
        end = len(s)
        while end > start and not s[end - 1].isalnum():
            end -= 1
        return s[:start], s[start:end], s[end:]

    def is_small(w):
        return split_edges(w)[1].lower() in small_words

    def cap_first_letter(s):
        # Uppercase the first alphabetic character of an already-lowercased piece.
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_word(word, capitalize):
        # Format one word (no whitespace, no hyphen split). Internal punctuation such as
        # the apostrophe in "NASA's" or "don't" is kept; only the first word piece
        # gets the capitalize flag, and acronym pieces are always uppercased.
        lead, core, trail = split_edges(word)
        if not core:
            return word
        pieces = re.split(r"(\W+)", core)  # odd indices are separators
        out = []
        first = True
        for k, piece in enumerate(pieces):
            if not piece or k % 2 == 1:
                out.append(piece)
                continue
            if piece.upper() in acronyms:
                formatted = piece.upper()
            elif first and capitalize:
                formatted = cap_first_letter(piece.lower())
            else:
                formatted = piece.lower()
            first = False
            out.append(formatted)
        return lead + "".join(out) + trail

    def ends_with_colon(tok):
        # True if the token ends with a colon, ignoring trailing closing punctuation.
        j = len(tok)
        while j > 0 and not tok[j - 1].isalnum() and tok[j - 1] != ":":
            j -= 1
        return j > 0 and tok[j - 1] == ":"

    # Indices of tokens that contain at least one letter or digit.
    word_idx = [i for i, t in enumerate(tokens) if split_edges(t)[1]]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_w, last_w = word_idx[0], word_idx[-1]

    out = []
    for i, token in enumerate(tokens):
        lead, core, trail = split_edges(token)
        if not core:
            # Pure punctuation token: keep as-is.
            out.append(token)
            continue

        # Principal: first word, last word, or word immediately after a colon.
        principal = i in (first_w, last_w) or (i > 0 and ends_with_colon(tokens[i - 1]))

        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = not is_small(part)
                fixed.append(format_word(part, capitalize))
            core_out = "-".join(fixed)
        else:
            core_out = format_word(core, principal or not is_small(core))

        out.append(lead + core_out + trail)

    return " ".join(out)