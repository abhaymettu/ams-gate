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
    hyphen_left_re = re.compile(r"[^\W_]-$")
    hyphen_right_re = re.compile(r"-[^\W_]")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    tokens = text.split(" ")
    word_idx = [i for i, tok in enumerate(tokens) if part_re.search(tok)]
    if not word_idx:
        raise ValueError("title must contain at least one letter or digit")
    first_idx, last_idx = word_idx[0], word_idx[-1]

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    def fix_token(tok, special):
        out = []
        pos = 0
        for m in part_re.finditer(tok):
            s, e = m.span()
            part = m.group(0)
            out.append(tok[pos:s])
            joined_left = hyphen_left_re.search(tok[:s]) is not None
            joined_right = hyphen_right_re.match(tok[e:]) is not None
            head = head_re.match(part).group(0)
            if head.upper() in acronyms:
                out.append(cap(part))
            elif joined_left and joined_right:
                # Inner part of a hyphenated word: small-word rule only.
                # The first/last-word exception applies to the whole word,
                # not to its inner parts.
                if part.lower() in small_words:
                    out.append(part.lower())
                else:
                    out.append(cap(part))
            elif joined_left or joined_right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            elif special or part.lower() not in small_words:
                # Standalone word: capitalize if first/last/after colon,
                # or if it is not a small word.
                out.append(cap(part))
            else:
                out.append(part.lower())
            pos = e
        out.append(tok[pos:])
        return "".join(out)

    result = []
    for i, tok in enumerate(tokens):
        if not part_re.search(tok):
            result.append(tok)
            continue
        special = (
            i == first_idx
            or i == last_idx
            or (i > 0 and tokens[i - 1].endswith(":"))
        )
        result.append(fix_token(tok, special))
    return " ".join(result)