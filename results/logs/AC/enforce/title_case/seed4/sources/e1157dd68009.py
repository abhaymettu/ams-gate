def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")
    if not any(ch.isalnum() for ch in x):
        raise ValueError("title must contain at least one letter or digit")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    closers = ")]}\"'\u201d\u2019"
    apostrophes = "'\u2019"

    def is_word(token):
        return any(ch.isalnum() for ch in token)

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def fix_core(core, capitalize):
        upper = core.upper()
        if upper in acronyms:
            return upper
        # Possessive of an acronym, e.g. "NASA's".
        if (len(core) > 2 and core[-2] in apostrophes and core[-1] in "sS"
                and core[:-2].upper() in acronyms):
            return core[:-2].upper() + core[-2] + "s"
        if capitalize:
            return cap_first_letter(core)
        return core.lower()

    def fix_piece(piece, principal):
        # Split off attached punctuation so it is preserved unchanged.
        start = 0
        while start < len(piece) and not piece[start].isalnum():
            start += 1
        end = len(piece)
        while end > start and not piece[end - 1].isalnum():
            end -= 1
        lead, core, trail = piece[:start], piece[start:end], piece[end:]
        if not core:
            return piece
        capitalize = principal or core.lower() not in small_words
        return lead + fix_core(core, capitalize) + trail

    # First and last positions refer to words, not to punctuation-only tokens.
    word_positions = [i for i, t in enumerate(tokens) if is_word(t)]
    first_word = word_positions[0]
    last_word = word_positions[-1]

    out = []
    for i, token in enumerate(tokens):
        if not is_word(token):
            out.append(token)
            continue

        # Principal position: first word, last word, or word right after a colon.
        principal = (
            i == first_word
            or i == last_word
            or (i > 0 and tokens[i - 1].rstrip(closers).endswith(":"))
        )

        pieces = token.split("-")
        n = len(pieces)
        if n == 1:
            fixed = fix_piece(token, principal)
        else:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            fixed = "-".join(
                fix_piece(p, j == 0 or j == n - 1) for j, p in enumerate(pieces)
            )
        out.append(fixed)

    return " ".join(out)