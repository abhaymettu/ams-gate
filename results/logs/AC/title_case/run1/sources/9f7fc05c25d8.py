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

    def fix_part(part, hyph_left, hyph_right, special):
        head = head_re.match(part).group(0)
        if head.upper() in acronyms:
            return cap(part)
        if hyph_left and hyph_right:
            # Inner part of a hyphenated word: small-word rule only;
            # first/last/colon position does not apply to inner parts.
            return part.lower() if part.lower() in small_words else cap(part)
        if hyph_left or hyph_right:
            # First or last part of a hyphenated word: always capitalize.
            return cap(part)
        # Standalone word.
        if special or part.lower() not in small_words:
            return cap(part)
        return part.lower()

    def fix_token(i, tok):
        out = []
        pos = 0
        token_special = i in (first_pos, last_pos)
        for n, m in enumerate(part_re.finditer(tok)):
            s, e = m.span()
            out.append(tok[pos:s])
            left = hyphen_left_re.search(tok[:s]) is not None
            right = hyphen_right_re.match(tok[e:]) is not None
            after_colon = tok[:s].endswith(":") or (
                n == 0 and i > 0 and tokens[i - 1].endswith(":")
            )
            special = token_special or after_colon
            out.append(fix_part(m.group(0), left, right, special))
            pos = e
        out.append(tok[pos:])
        return "".join(out)

    return " ".join(fix_token(i, tok) for i, tok in enumerate(tokens))