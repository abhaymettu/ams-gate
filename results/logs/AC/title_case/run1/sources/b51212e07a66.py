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
    # A "part" is a run of letters/digits, allowing internal apostrophes.
    part_re = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
    head_re = re.compile(r"[^\W_]+")
    alnum_re = re.compile(r"[^\W_]")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    parts = list(part_re.finditer(text))
    if not parts:
        raise ValueError("title must contain at least one letter or digit")

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    out = []
    pos = 0
    last_index = len(parts) - 1
    for idx, m in enumerate(parts):
        s, e = m.span()
        part = m.group(0)
        out.append(text[pos:s])

        # Is this part joined to a neighbour by a hyphen?
        left = (
            s >= 2
            and text[s - 1] == "-"
            and alnum_re.fullmatch(text[s - 2]) is not None
        )
        right = (
            e + 1 < len(text)
            and text[e] == "-"
            and alnum_re.fullmatch(text[e + 1]) is not None
        )

        # Special: first or last part of the title, or first part right after a colon.
        after_colon = re.search(r":\s*\Z", text[:s]) is not None
        special = idx == 0 or idx == last_index or after_colon

        head = head_re.match(part).group(0)
        if head.upper() in acronyms:
            out.append(cap(part))
        elif left != right:
            # First or last part of a hyphenated word: always capitalize.
            out.append(cap(part))
        elif special:
            out.append(cap(part))
        elif part.lower() in small_words:
            out.append(part.lower())
        else:
            out.append(cap(part))
        pos = e

    out.append(text[pos:])
    return "".join(out)