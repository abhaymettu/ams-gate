import re


def solve(x):
    """Format a string as a title using title-case style rules.

    - Whitespace is collapsed to single spaces.
    - The first and last word are always capitalized.
    - Small words stay lowercase unless first, last, or right after a colon.
    - In a hyphenated word, the first and last parts are always capitalized;
      inner parts follow the small-word rule (the first/last/colon rule does
      not apply to inner hyphen parts).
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

    def fix_token(tok, tok_index):
        out = []
        pos = 0
        prev_ends_colon = tok_index > 0 and tokens[tok_index - 1].endswith(":")
        is_edge_word = tok_index in (first_pos, last_pos)
        for m in part_re.finditer(tok):
            s, e = m.span()
            out.append(tok[pos:s])
            part = m.group(0)

            # Is this part joined to a neighbour by a hyphen?
            left = hyphen_left_re.search(tok[:s]) is not None
            right = hyphen_right_re.match(tok[e:]) is not None

            head = head_re.match(part).group(0)
            after_colon = (s == 0 and prev_ends_colon) or tok[:s].endswith(":")

            if head.upper() in acronyms:
                out.append(cap(part))
            elif left != right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            elif left and right:
                # Inner part of a hyphenated word: small-word rule only.
                if part.lower() in small_words:
                    out.append(part.lower())
                else:
                    out.append(cap(part))
            elif is_edge_word or after_colon:
                # Standalone word that is first, last, or follows a colon.
                out.append(cap(part))
            elif part.lower() in small_words:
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
        result.append(fix_token(tok, i))
    return " ".join(result)