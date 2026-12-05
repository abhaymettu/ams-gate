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

    def fix_token(tok, i):
        # The title's first/last word, or the word right after a colon,
        # is forced to capitalize. Only its first or last part is affected;
        # the hyphen rule governs the parts inside a hyphenated word.
        after_colon = i > 0 and tokens[i - 1].endswith(":")
        is_first_word = i == first_pos or after_colon
        is_last_word = i == last_pos

        matches = list(part_re.finditer(tok))
        out = []
        pos = 0
        for k, m in enumerate(matches):
            s, e = m.span()
            out.append(tok[pos:s])
            part = m.group(0)
            head = head_re.match(part).group(0)

            # Is this part joined to a neighbour by a hyphen?
            left = re.search(r"[^\W_]-$", tok[:s]) is not None
            right = re.match(r"-[^\W_]", tok[e:]) is not None
            hyphen_edge = left != right  # first or last part of a hyphenated word

            first_part = k == 0
            last_part = k == len(matches) - 1
            forced = (
                hyphen_edge
                or (first_part and is_first_word)
                or (last_part and is_last_word)
            )

            if head.upper() in acronyms or forced:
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