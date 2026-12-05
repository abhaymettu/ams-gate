import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or immediately after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule only (position does not matter).
    - Listed acronyms are rendered uppercase.
    - Punctuation attached to words is preserved.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")

    small_words = {
        "a", "an", "and", "as", "at", "but", "by", "for", "in",
        "nor", "of", "on", "or", "so", "the", "to", "up", "yet",
    }
    acronyms = {
        "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL",
        "GPU", "CPU", "USA", "NATO",
    }

    # A "part" is a run of letters/digits, allowing internal apostrophes.
    part_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    part_re = re.compile(part_pat)
    head_re = re.compile(r"[^\W_]+")
    # A "word" is one or more parts joined by single hyphens.
    word_re = re.compile(part_pat + r"(?:-" + part_pat + r")*")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    first_idx, last_idx = 0, len(matches) - 1

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    def fix_word(word, special):
        parts = list(part_re.finditer(word))
        n = len(parts)
        pieces = []
        pos = 0
        for idx, m in enumerate(parts):
            s, e = m.span()
            pieces.append(word[pos:s])  # hyphen separators, kept as-is
            part = m.group(0)
            head = head_re.match(part).group(0)
            if head.upper() in acronyms:
                out = cap(part)
            elif n > 1:
                # Hyphenated word: first and last parts always capitalized.
                if idx == 0 or idx == n - 1:
                    out = cap(part)
                elif part.lower() in small_words:
                    out = part.lower()
                else:
                    out = cap(part)
            elif special or part.lower() not in small_words:
                out = cap(part)
            else:
                out = part.lower()
            pieces.append(out)
            pos = e
        pieces.append(word[pos:])
        return "".join(pieces)

    out = []
    pos = 0
    for idx, m in enumerate(matches):
        s, e = m.span()
        out.append(text[pos:s])
        before = text[:s].rstrip(" ")
        special = (
            idx == first_idx
            or idx == last_idx
            or before.endswith(":")
        )
        out.append(fix_word(m.group(0), special))
        pos = e
    out.append(text[pos:])
    return "".join(out)