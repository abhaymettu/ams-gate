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
    hyphen_before_re = re.compile(r"[^\W_]-\Z")
    hyphen_after_re = re.compile(r"-[^\W_]")
    colon_before_re = re.compile(r":\W*\Z")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(part_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    last_index = len(matches) - 1

    def head_of(part):
        return head_re.match(part).group(0)

    def cap(part):
        head = head_of(part)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    pieces = []
    pos = 0
    for idx, m in enumerate(matches):
        s, e = m.span()
        part = m.group(0)
        pieces.append(text[pos:s])

        # Hyphen joins: is this part attached to a neighbour on each side?
        left = hyphen_before_re.search(text, 0, s) is not None
        right = hyphen_after_re.match(text, e) is not None

        # Positional exemptions: first/last word of the title, or right after a colon.
        first_word = idx == 0
        last_word = idx == last_index
        after_colon = colon_before_re.search(text, 0, s) is not None

        if head_of(part).upper() in acronyms:
            out = cap(part)
        elif left != right:
            # First or last part of a hyphenated word: always capitalize.
            out = cap(part)
        elif first_word or last_word or after_colon:
            out = cap(part)
        elif part.lower() in small_words:
            out = part.lower()
        else:
            out = cap(part)

        pieces.append(out)
        pos = e

    pieces.append(text[pos:])
    return "".join(pieces)