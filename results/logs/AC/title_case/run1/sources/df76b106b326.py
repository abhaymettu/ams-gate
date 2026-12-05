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

    # A part is a run of letters/digits with optional internal apostrophes.
    # A word is one or more parts joined by single hyphens.
    part = r"[^\W_]+(?:['\u2019][^\W_]+)*"
    word_re = re.compile(rf"{part}(?:-{part})*")
    head_re = re.compile(r"[^\W_]+")
    colon_re = re.compile(r":\s*$")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    matches = list(word_re.finditer(text))
    if not matches:
        raise ValueError("title must contain at least one letter or digit")
    last_index = len(matches) - 1

    def cap(seg):
        head = head_re.match(seg).group(0)
        rest = seg[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    def fix_word(word, special):
        segs = word.split("-")
        n = len(segs)
        out = []
        for j, seg in enumerate(segs):
            head = head_re.match(seg).group(0)
            if head.upper() in acronyms:
                out.append(cap(seg))
            elif n > 1 and (j == 0 or j == n - 1):
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(seg))
            elif n == 1 and special:
                # Non-hyphenated first/last word or word after a colon.
                out.append(cap(seg))
            elif seg.lower() in small_words:
                out.append(seg.lower())
            else:
                out.append(cap(seg))
        return "-".join(out)

    result = []
    pos = 0
    for idx, m in enumerate(matches):
        special = (
            idx == 0
            or idx == last_index
            or colon_re.search(text[:m.start()]) is not None
        )
        result.append(text[pos:m.start()])
        result.append(fix_word(m.group(0), special))
        pos = m.end()
    result.append(text[pos:])
    return "".join(result)