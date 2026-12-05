import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word of the title are always capitalized.
    - A word immediately after a colon is always capitalized.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule.
    - Small words stay lowercase otherwise.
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
    after_colon_gap_re = re.compile(r":\s*")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(part_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    last_idx = len(matches) - 1

    def render(part, force_cap):
        head = head_re.match(part).group(0)
        rest = part[len(head):].lower()
        if head.upper() in acronyms:
            return head.upper() + rest
        if force_cap or part.lower() not in small_words:
            return head[:1].upper() + head[1:].lower() + rest
        return part.lower()

    out = []
    pos = 0
    prev_end = 0
    for i, m in enumerate(matches):
        s, e = m.span()
        part = m.group(0)
        gap = text[prev_end:s]
        prev_end = e

        # Is this part joined to a neighbour by a hyphen?
        left = s >= 2 and text[s - 1] == "-" and text[s - 2].isalnum()
        right = e + 1 < len(text) and text[e] == "-" and text[e + 1].isalnum()

        force_cap = (
            i == 0                                  # first word of title
            or i == last_idx                        # last word of title
            or after_colon_gap_re.fullmatch(gap) is not None  # right after a colon
            or left != right                        # first or last part of a hyphenated word
        )

        out.append(text[pos:s])
        out.append(render(part, force_cap))
        pos = e
    out.append(text[pos:])
    return "".join(out)