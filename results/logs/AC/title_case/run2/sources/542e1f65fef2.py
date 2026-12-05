import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
# Leading punctuation, the word core (starts and ends with a word character), trailing punctuation.
_TOKEN_RE = re.compile(r"^(\W*)(.*?)(\W*)$")
# Splits out colons so that a colon inside a token (e.g. "Part:two") is still a boundary.
_COLON_SPLIT_RE = re.compile(r"(:)")


def _case_word(word, capitalize):
    if word.upper() in _UPPERCASE_WORDS:
        return word.upper()
    if capitalize:
        return word[:1].upper() + word[1:].lower()
    return word.lower()


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")

    # split() collapses all whitespace runs to single separators.
    tokens = x.split()
    if not tokens:
        raise ValueError("x must contain at least one word")

    # Each whitespace token becomes a row of segments; a colon is its own segment.
    rows = [[s for s in _COLON_SPLIT_RE.split(tok) if s] for tok in tokens]

    # Parse every non-colon segment into (leading punctuation, core, trailing punctuation).
    parts = {}
    for r, row in enumerate(rows):
        for c, seg in enumerate(row):
            if seg != ":":
                parts[(r, c)] = _TOKEN_RE.match(seg).groups()

    word_keys = [k for k, (_, core, _) in parts.items() if core]
    if not word_keys:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_keys[0], word_keys[-1]

    after_colon = False
    out_rows = []
    for r, row in enumerate(rows):
        out_segs = []
        for c, seg in enumerate(row):
            if seg == ":":
                out_segs.append(seg)
                after_colon = True
                continue

            lead, core, trail = parts[(r, c)]
            if not core:
                # Punctuation-only segment: keep it unchanged. It does not clear
                # after_colon, so the next real word still follows the colon.
                out_segs.append(seg)
                continue

            forced = (r, c) in (first, last) or after_colon
            after_colon = False

            pieces = core.split("-")
            nonempty = [j for j, p in enumerate(pieces) if p]
            hyphenated = len(nonempty) > 1
            ends = (nonempty[0], nonempty[-1])

            for j in nonempty:
                piece = pieces[j]
                if hyphenated and j in ends:
                    # Hyphenated word: first and last parts are always capitalized.
                    capitalize = True
                else:
                    # Small words stay lowercase unless forced (first/last word or after a colon).
                    capitalize = forced or piece.lower() not in _SMALL_WORDS
                pieces[j] = _case_word(piece, capitalize)

            out_segs.append(lead + "-".join(pieces) + trail)
        out_rows.append("".join(out_segs))

    return " ".join(out_rows)