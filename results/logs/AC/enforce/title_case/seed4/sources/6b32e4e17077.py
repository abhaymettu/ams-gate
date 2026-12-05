def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    import re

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
    apostrophes = ("'", "\u2019")

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_part(part, capitalize):
        # Format a hyphen-free piece. Words are separated by punctuation
        # (apostrophe in "don't", slash in "HTTP/2"); separators are kept as written.
        out = []
        after_apostrophe = False
        for idx, piece in enumerate(re.split(r"([\W_]+)", part)):
            if idx % 2 == 1:
                out.append(piece)
                after_apostrophe = piece in apostrophes
            elif piece:
                if piece.upper() in acronyms:
                    out.append(piece.upper())
                elif after_apostrophe or not capitalize:
                    out.append(piece.lower())
                else:
                    out.append(cap_first_letter(piece))
                after_apostrophe = False
        return "".join(out)

    def format_core(core, principal):
        # core starts and ends with a letter or digit.
        if "-" in core:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = core.split("-")
            last_part = len(parts) - 1
            fixed = []
            for j, part in enumerate(parts):
                if j == 0 or j == last_part:
                    capitalize = True
                else:
                    bare = re.sub(r"^\W+|\W+$", "", part)
                    capitalize = bare.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            return "-".join(fixed)
        return format_part(core, principal or core.lower() not in small_words)

    # Indices of tokens that contain at least one letter or digit.
    word_idx = [i for i, t in enumerate(tokens) if any(ch.isalnum() for ch in t)]
    first_word, last_word = word_idx[0], word_idx[-1]

    out = []
    after_colon = False
    for i, token in enumerate(tokens):
        ends_colon = token.rstrip(closers).endswith(":")

        # Split off attached punctuation so it is preserved unchanged.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        lead, core, trail = token[:start], token[start:end], token[end:]

        if not core:
            # Punctuation-only token: keep it, but let a colon carry over to the next word.
            out.append(token)
            after_colon = after_colon or ends_colon
            continue

        # Principal position: first word, last word, or word right after a colon.
        principal = i in (first_word, last_word) or after_colon
        out.append(lead + format_core(core, principal) + trail)
        after_colon = ends_colon

    return " ".join(out)