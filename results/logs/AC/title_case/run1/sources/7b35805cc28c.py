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
    apostrophe_re = re.compile(r"['\u2019]")
    colon_gap_re = re.compile(r":\W*$")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(part_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    n = len(matches)

    def case_part(part, lowercase_small):
        core = apostrophe_re.split(part, maxsplit=1)[0]
        if core.upper() in acronyms:
            return core.upper() + part[len(core):].lower()
        if lowercase_small:
            return part.lower()
        return part[:1].upper() + part[1:].lower()

    out = []
    pos = 0
    for i, m in enumerate(matches):
        start, end = m.span()
        part = m.group(0)
        prev_end = matches[i - 1].end() if i > 0 else 0
        next_start = matches[i + 1].start() if i + 1 < n else None

        # Parts of one hyphenated word are joined by a bare "-" between them.
        left_join = i > 0 and text[prev_end:start] == "-"
        right_join = next_start is not None and text[end:next_start] == "-"
        after_colon = i > 0 and colon_gap_re.search(text[prev_end:start]) is not None
        is_small = part.lower() in small_words

        if left_join and right_join:
            # Inner part of a hyphenated word: small-word rule only.
            lowercase_small = is_small
        elif left_join or right_join:
            # First or last part of a hyphenated word: always capitalize.
            lowercase_small = False
        else:
            # Standalone word: positional exceptions apply per part.
            lowercase_small = (
                is_small and i != 0 and i != n - 1 and not after_colon
            )

        out.append(text[pos:start])
        out.append(case_part(part, lowercase_small))
        pos = end
    out.append(text[pos:])
    return "".join(out)