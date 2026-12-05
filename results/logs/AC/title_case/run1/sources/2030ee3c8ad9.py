import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule.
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

    # A "part" is a run of letters/digits with optional internal apostrophes.
    # A "word" is one or more parts joined by hyphens.
    apos = r"['\u2019]"
    part = rf"[^\W_]+(?:{apos}[^\W_]+)*"
    word_re = re.compile(rf"{part}(?:-{part})*")
    leading_re = re.compile(r"[^\W_]+")
    colon_before_re = re.compile(r":\W*$")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def cap(p):
        head = leading_re.match(p).group(0)
        rest = p[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        return head[:1].upper() + head[1:].lower() + rest

    def fix_word(word, boundary):
        # boundary: word is first, last, or immediately after a colon.
        parts = word.split("-")
        n = len(parts)
        out = []
        for k, p in enumerate(parts):
            if leading_re.match(p).group(0).upper() in acronyms:
                out.append(cap(p))
            elif n > 1 and k in (0, n - 1):
                # First and last parts of a hyphenated word: always capitalize.
                out.append(cap(p))
            elif n > 1:
                # Inner parts of a hyphenated word: small-word rule only.
                out.append(p.lower() if p.lower() in small_words else cap(p))
            elif boundary or p.lower() not in small_words:
                out.append(cap(p))
            else:
                out.append(p.lower())
        return "-".join(out)

    pieces = []
    pos = 0
    last_index = len(matches) - 1
    for i, m in enumerate(matches):
        s, e = m.span()
        boundary = (
            i == 0
            or i == last_index
            or colon_before_re.search(text[:s]) is not None
        )
        pieces.append(text[pos:s])
        pieces.append(fix_word(m.group(0), boundary))
        pos = e
    pieces.append(text[pos:])
    return "".join(pieces)