import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule regardless of word position.
    - Listed acronyms are rendered uppercase.
    - Punctuation attached to words is preserved.
    """
    if not isinstance(x, str):
        raise TypeError(f"title must be a str, not {type(x).__name__}")
    if re.search(r"[\x00-\x08\x0e-\x1f\x7f]", x):
        raise ValueError("title must not contain control characters")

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
    # A token ends a colon clause if the colon is followed only by closing quotes/brackets.
    colon_re = re.compile(r":[\"'\u201d\u2019)\]]*$")

    text = " ".join(x.split())
    if not text:
        raise ValueError("title must contain at least one non-whitespace character")

    tokens = text.split(" ")
    word_positions = [i for i, tok in enumerate(tokens) if part_re.search(tok)]
    if not word_positions:
        raise ValueError("title must contain at least one letter or digit")
    first_pos, last_pos = word_positions[0], word_positions[-1]

    def is_small(part):
        return part.lower() in small_words

    def cap(part):
        head = head_re.match(part).group(0)
        rest = part[len(head):]
        if head.upper() in acronyms:
            cased = head.upper()
        else:
            cased = head[:1].upper() + head[1:].lower()
        return cased + rest.lower()

    def fix_token(tok, edge_word, after_colon):
        out = []
        pos = 0
        for m in part_re.finditer(tok):
            s, e = m.span()
            out.append(tok[pos:s])
            part = m.group(0)
            left = re.search(r"[^\W_]-$", tok[:s]) is not None
            right = re.match(r"-[^\W_]", tok[e:]) is not None
            head = head_re.match(part).group(0)

            if head.upper() in acronyms:
                out.append(cap(part))
            elif left != right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            elif left and right:
                # Inner part of a hyphenated word: small-word rule only.
                out.append(part.lower() if is_small(part) else cap(part))
            else:
                # Standalone word: small-word rule unless first, last, or after a colon.
                if (edge_word or after_colon) or not is_small(part):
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
        edge_word = i == first_pos or i == last_pos
        after_colon = i > 0 and colon_re.search(tokens[i - 1]) is not None
        result.append(fix_token(tok, edge_word, after_colon))
    return " ".join(result)