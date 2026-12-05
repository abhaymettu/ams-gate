import re
import unicodedata

_ACRONYMS = frozenset({"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"})
_SMALL_WORDS = frozenset({
    "a", "an", "and", "as", "at", "but", "by", "for", "in", "nor",
    "of", "on", "or", "so", "the", "to", "up", "yet",
})

# Punctuation that may sit between a colon and the next word, e.g. Note: "a tale".
_OPENING_PUNCT = "\"'([{\u201c\u2018\u00ab"

# A word is a run of letters/digits, optionally with internal apostrophes (don't, rock'n'roll).
_WORD = r"[^\W_]+(?:['\u2019][^\W_]+)*"
_WORD_RE = re.compile(_WORD)
# A hyphenated group is words joined by single hyphens with no spaces (state-of-the-art).
_GROUP_RE = re.compile(_WORD + r"(?:-" + _WORD + r")*")
_APOS_RE = re.compile(r"['\u2019]")
_APOS_SPLIT_RE = re.compile(r"(['\u2019])")  # capturing, so apostrophes are kept


def _acronym_form(head):
    """Return the uppercase form of head if it is a listed acronym (optionally plural), else None."""
    if head.upper() in _ACRONYMS:
        return head.upper()
    if len(head) > 1 and head[-1] in "sS" and head[:-1].upper() in _ACRONYMS:
        return head[:-1].upper() + head[-1].lower()  # CPUs, GPUs
    return None


def _format_word(word, capitalize):
    """Case one word. Acronyms are uppercased; apostrophe segments are kept and cased separately."""
    parts = _APOS_SPLIT_RE.split(word)  # [seg, apos, seg, apos, seg, ...]
    segments = parts[0::2]
    apostrophes = parts[1::2]
    head = segments[0]

    acr = _acronym_form(head)
    if acr is not None:
        formatted = [acr]
        rest_capitalize = False
    elif capitalize:
        formatted = [head[:1].upper() + head[1:].lower()]
        rest_capitalize = True
    else:
        formatted = [head.lower()]
        rest_capitalize = False

    for seg in segments[1:]:
        if rest_capitalize and len(seg) > 1:
            formatted.append(seg[:1].upper() + seg[1:].lower())  # O'Reilly, Rock'n'Roll
        else:
            formatted.append(seg.lower())  # don't -> Don't, it's -> It's

    result = formatted[0]
    for apos, seg in zip(apostrophes, formatted[1:]):
        result += apos + seg
    return result


def _follows_colon(text, pos):
    """True if the word starting at pos is immediately preceded by a colon (ignoring spaces and opening quotes)."""
    before = text[:pos].rstrip().rstrip(_OPENING_PUNCT).rstrip()
    return before.endswith(":")


def solve(x):
    """Format text as a title.

    Rules:
      * Whitespace is collapsed to single spaces.
      * The first and last word and every principal word are capitalized.
      * Small words stay lowercase unless they are first, last, or immediately
        after a colon.
      * In a hyphenated word, the first and last parts are capitalized and the
        small-word rule applies to the parts in between.
      * Listed acronyms (and their plurals) are rendered uppercase.
      * Attached punctuation is preserved.
    """
    # Validate input.
    if not isinstance(x, str):
        raise TypeError(f"solve() expects a str, got {type(x).__name__}")
    if any(unicodedata.category(ch) == "Cc" and not ch.isspace() for ch in x):
        raise ValueError("input contains control characters")

    text = " ".join(x.split())
    if not text:
        raise ValueError("input must contain at least one non-whitespace character")
    if not _WORD_RE.search(text):
        raise ValueError("input must contain at least one letter or digit")

    # Collect every word with its span, whether it is an edge part of a
    # hyphenated group, and whether it is the first word right after a colon.
    words = []
    for group in _GROUP_RE.finditer(text):
        cores = list(_WORD_RE.finditer(group.group()))
        count = len(cores)
        group_after_colon = _follows_colon(text, group.start())
        for idx, core in enumerate(cores):
            edge = count > 1 and idx in (0, count - 1)
            words.append((
                group.start() + core.start(),
                group.start() + core.end(),
                edge,
                group_after_colon and idx == 0,
            ))

    last = len(words) - 1
    pieces = []
    cursor = 0
    for i, (start, end, edge, after_colon) in enumerate(words):
        word = text[start:end]
        head = _APOS_RE.split(word, maxsplit=1)[0]
        capitalize = (
            i == 0
            or i == last
            or edge
            or after_colon
            or head.lower() not in _SMALL_WORDS
        )
        pieces.append(text[cursor:start])
        pieces.append(_format_word(word, capitalize))
        cursor = end
    pieces.append(text[cursor:])

    return "".join(pieces)