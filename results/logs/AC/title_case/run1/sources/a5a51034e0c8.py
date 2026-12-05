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

    def fix_token(tok, index):
        # Context is decided per token, but applied per part so that
        # hyphenated inner parts keep the small-word rule.
        after_colon = index > 0 and tokens[index - 1].endswith(":")
        is_first_tok = index == first_pos
        is_last_tok = index == last_pos

        matches = list(part_re.finditer(tok))
        out = []
        pos = 0
        for j, m in enumerate(matches):
            s, e = m.span()
            out.append(tok[pos:s])
            part = m.group(0)

            # Is this part joined to a neighbour by a hyphen?
            left = re.search(r"[^\W_]-$", tok[:s]) is not None
            right = re.match(r"-[^\W_]", tok[e:]) is not None
            hyphen_edge = left != right  # first or last part of a hyphenated word

            head = head_re.match(part).group(0)
            is_first_part = j == 0
            is_last_part = j == len(matches) - 1

            # Title-level anchors: the title's first word, the title's last
            # word, and the first part of a word right after a colon.
            anchored = (
                (is_first_tok and is_first_part)
                or (is_last_tok and is_last_part)
                or (after_colon and is_first_part)
            )

            if head.upper() in acronyms or anchored or hyphen_edge:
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