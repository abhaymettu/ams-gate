def solve(x):
    """Format text as a title: collapse whitespace, apply small-word and acronym rules."""
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"expected str, got {type(x).__name__}")
    tokens = x.split()
    if not tokens:
        raise ValueError("title must contain at least one non-whitespace character")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of",
        "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}

    def split_affixes(token):
        # Split attached leading/trailing punctuation from the word core.
        start = 0
        while start < len(token) and not token[start].isalnum():
            start += 1
        end = len(token)
        while end > start and not token[end - 1].isalnum():
            end -= 1
        return token[:start], token[start:end], token[end:]

    def ends_with_colon(token):
        # True if a colon appears in the trailing punctuation of the token,
        # e.g. "Title:", "Title:)", "Title:\u201d", or a bare ":".
        i = len(token)
        while i > 0 and not token[i - 1].isalnum():
            if token[i - 1] == ":":
                return True
            i -= 1
        return False

    def acronym_form(word):
        # Return the uppercase acronym for word (also allowing a possessive 's), or None.
        upper = word.upper()
        if upper in acronyms:
            return upper
        if upper.endswith("'S") or upper.endswith("\u2019S"):
            base = upper[:-2]
            if base in acronyms:
                return base + word[-2:].lower()
        return None

    def cap_first_letter(s):
        # Lowercase the word, then uppercase its first alphabetic character.
        s = s.lower()
        for i, ch in enumerate(s):
            if ch.isalpha():
                return s[:i] + ch.upper() + s[i + 1:]
        return s

    def format_part(part, capitalize):
        if not part:
            return part
        acro = acronym_form(part)
        if acro is not None:
            return acro
        if capitalize:
            return cap_first_letter(part)
        return part.lower()

    def format_word(word, principal):
        if "-" in word:
            # Hyphenated word: first and last parts are always capitalized;
            # middle parts follow the small-word rule.
            parts = word.split("-")
            n = len(parts)
            fixed = []
            for j, part in enumerate(parts):
                if j == 0 or j == n - 1:
                    capitalize = True
                else:
                    capitalize = part.lower() not in small_words
                fixed.append(format_part(part, capitalize))
            return "-".join(fixed)
        capitalize = principal or word.lower() not in small_words
        return format_part(word, capitalize)

    def format_core(core, principal, is_last):
        # Text after an internal colon starts a new principal position.
        # The final piece of the overall last word is principal too.
        pieces = core.split(":")
        n = len(pieces)
        res = []
        for k, piece in enumerate(pieces):
            if not piece:
                res.append(piece)
                continue
            p = principal or k > 0 or (is_last and k == n - 1)
            res.append(format_word(piece, p))
        return ":".join(res)

    # First and last *words* (ignoring pure-punctuation tokens such as a dangling dash).
    parts = [split_affixes(t) for t in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_word, last_word = word_positions[0], word_positions[-1]

    out = []
    colon_before = False
    for i, token in enumerate(tokens):
        lead, core, trail = parts[i]
        if not core:
            out.append(token)
            colon_before = ends_with_colon(token)
            continue
        principal = i == first_word or colon_before or ":" in lead
        out.append(lead + format_core(core, principal, i == last_word) + trail)
        colon_before = ends_with_colon(token)

    return " ".join(out)