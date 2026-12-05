import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule (the first/last/after-colon
      exceptions apply to whole words, not to inner hyphen parts).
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
    hyphen_before_re = re.compile(r"[^\W_]-$")
    hyphen_after_re = re.compile(r"-[^\W_]")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    tokens = text.split(" ")
    word_positions = [i for i, tok in enumerate(tokens) if part_re.search(tok)]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_pos, last_pos = word_positions[0], word_positions[-1]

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
            out.append(tok[pos:s])
            part = m.group(0)
            head = head_re.match(part).group(0)
            # Is this part joined to a neighbour by a hyphen?
            left = hyphen_before_re.search(tok[:s]) is not None
            right = hyphen_after_re.match(tok[e:]) is not None

            if head.upper() in acronyms:
                out.append(cap(part))
            elif left != right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            elif left and right:
                # Inner part of a hyphenated word: small-word rule only,
                # with no first/last/after-colon exception.
                if part.lower() in small_words:
                    out.append(part.lower())
                else:
                    out.append(cap(part))
            elif part.lower() in small_words and not special:
                # Standalone part (not hyphenated).
                out.append(part.lower())
            else:
                out.append(cap(part))
            pos = e
        out.append(tok[pos:])
        return "".join(out)

    result = []
    for i, tok in enumerate(tokens):
        if not part_re.search(tok):
            result.append(tok)
            continue
        special = (
            i == first_pos
            or i == last_pos
            or (i > 0 and tokens[i - 1].endswith(":"))
        )
        result.append(fix_token(tok, special))
    return " ".join(result)