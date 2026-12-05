import re

_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})
_UPPERCASE_WORDS = frozenset({
    "NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO",
})
_WORD_CHAR_RE = re.compile(r"\w")
_WORD_RUN_RE = re.compile(r"\w+")


def _is_word_char(c):
    return _WORD_CHAR_RE.match(c) is not None


def _split_token(tok):
    """Split a token into (leading punctuation, core, trailing punctuation).

    The core starts and ends with a word character. A token with no word
    characters is returned as (tok, "", "").
    """
    start = next((i for i, c in enumerate(tok) if _is_word_char(c)), None)
    if start is None:
        return tok, "", ""
    end = len(tok)
    while not _is_word_char(tok[end - 1]):
        end -= 1
    return tok[:start], tok[start:end], tok[end:]


def _case_piece(piece, capitalize):
    """Case the word runs inside one hyphen-free piece.

    Known acronyms are always uppercase. Otherwise only the first word run is
    capitalized (when requested) and every other run is lowercased, so
    apostrophes and other attached punctuation stay in place.
    """
    out = []
    pos = 0
    first_run = True
    for m in _WORD_RUN_RE.finditer(piece):
        out.append(piece[pos:m.start()])
        run = m.group()
        if run.upper() in _UPPERCASE_WORDS:
            out.append(run.upper())
        elif first_run and capitalize:
            out.append(run[:1].upper() + run[1:].lower())
        else:
            out.append(run.lower())
        first_run = False
        pos = m.end()
    out.append(piece[pos:])
    return "".join(out)


def solve(x):
    """Format text as a title using title-case style rules."""
    if not isinstance(x, str):
        raise TypeError(f"x must be a str, not {type(x).__name__}")
    tokens = x.split()  # splits on all whitespace; rejoining collapses it to single spaces
    if not tokens:
        raise ValueError("x must contain at least one word")

    parts = [_split_token(tok) for tok in tokens]
    word_positions = [i for i, (_, core, _) in enumerate(parts) if core]
    if not word_positions:
        raise ValueError("x must contain at least one letter or digit")
    first, last = word_positions[0], word_positions[-1]

    out = []
    after_colon = False
    for i, (lead, core, trail) in enumerate(parts):
        if not core:
            # Punctuation-only token: keep it as written. A colon here means the
            # next word follows a colon. Otherwise the previous state carries over.
            out.append(tokens[i])
            if ":" in tokens[i]:
                after_colon = True
            continue

        forced = i in (first, last) or after_colon or ":" in lead
        pieces = core.split("-")
        word_idx = [j for j, p in enumerate(pieces) if _WORD_CHAR_RE.search(p)]
        hyphenated = len(word_idx) > 1
        ends = {word_idx[0], word_idx[-1]}

        for j in word_idx:
            piece = pieces[j]
            if hyphenated:
                # Hyphenated word: first and last parts are always capitalized;
                # inner parts follow the small-word rule.
                capitalize = j in ends or piece.lower() not in _SMALL_WORDS
            else:
                # Single word: small words stay lowercase unless first, last,
                # or immediately after a colon.
                capitalize = forced or piece.lower() not in _SMALL_WORDS
            pieces[j] = _case_piece(piece, capitalize)

        out.append(lead + "-".join(pieces) + trail)
        after_colon = ":" in trail

    return " ".join(out)