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

    def fix_token(tok, lead_special, trail_special):
        # lead_special: the token's first part is the title's first word
        #               or the first word after a colon.
        # trail_special: the token's last part is the title's last word.
        parts = list(part_re.finditer(tok))
        n = len(parts)
        out = []
        pos = 0
        for j, m in enumerate(parts):
            s, e = m.span()
            out.append(tok[pos:s])
            part = m.group(0)
            hyphen_left = s >= 2 and tok[s - 1] == "-" and tok[s - 2].isalnum()
            hyphen_right = e + 1 < len(tok) and tok[e] == "-" and tok[e + 1].isalnum()
            head = head_re.match(part).group(0)

            if head.upper() in acronyms:
                out.append(cap(part))
            elif hyphen_left and hyphen_right:
                # Inner part of a hyphenated word: small-word rule applies.
                out.append(part.lower() if part.lower() in small_words else cap(part))
            elif hyphen_left or hyphen_right:
                # First or last part of a hyphenated word: always capitalize.
                out.append(cap(part))
            else:
                # Standalone part of the token.
                special = (j == 0 and lead_special) or (j == n - 1 and trail_special)
                if special or part.lower() not in small_words:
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
        lead_special = i == first_pos or (i > 0 and tokens[i - 1].endswith(":"))
        trail_special = i == last_pos
        result.append(fix_token(tok, lead_special, trail_special))
    return " ".join(result)