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
    part_pat = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    # A "word" is one or more parts joined by single hyphens.
    word_re = re.compile(rf"{part_pat}(?:-{part_pat})*")
    head_re = re.compile(r"[^\W_]+")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")

    def cap_head(head):
        return head[:1].upper() + head[1:].lower()

    def fix_word(word, special):
        parts = word.split("-")
        last_index = len(parts) - 1
        out = []
        for i, part in enumerate(parts):
            head = head_re.match(part).group(0)
            rest = part[len(head):].lower()
            if head.upper() in acronyms:
                cased = head.upper()
            elif len(parts) > 1:
                # Hyphenated word: first and last parts are always capitalized;
                # inner parts follow the small-word rule (no positional exemption).
                if i == 0 or i == last_index or part.lower() not in small_words:
                    cased = cap_head(head)
                else:
                    cased = head.lower()
            elif special or part.lower() not in small_words:
                # Standalone word: first/last/after-colon forces capitalization.
                cased = cap_head(head)
            else:
                cased = head.lower()
            out.append(cased + rest)
        return "-".join(out)

    pieces = []
    pos = 0
    last_idx = len(matches) - 1
    for idx, m in enumerate(matches):
        s, e = m.span()
        pieces.append(text[pos:s])  # preserve attached/surrounding punctuation
        special = (
            idx == 0
            or idx == last_idx
            or text[:s].rstrip().endswith(":")
        )
        pieces.append(fix_word(m.group(0), special))
        pos = e
    pieces.append(text[pos:])
    return "".join(pieces)