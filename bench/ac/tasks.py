"""The three fixed string-output tasks of STATEMENT-V03 AC.

Each task has 60 input families. Family indices 0 to 19 are selection, 20 to 44 confirm, and 45 to 59 held-out.
A concrete input is drawn by seeding numpy with [410, task index, family, seed], so every seed label gives one
reproducible input. The fixed quality draw uses seeds 40000 to 40009: 60 families x 10 seeds = 600 draws.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

SELECTION_FAMILIES = tuple(range(20))
CONFIRM_FAMILIES = tuple(range(20, 45))
HELDOUT_FAMILIES = tuple(range(45, 60))
SELECTION_SEEDS = tuple(range(10000, 10005))
CONFIRM_SEEDS = tuple(range(20000, 20003))
HELDOUT_SEEDS = tuple(range(30000, 30005))
FIXED_SEEDS = tuple(range(40000, 40010))
SPLIT = {"selection": SELECTION_FAMILIES, "confirm": CONFIRM_FAMILIES, "heldout": HELDOUT_FAMILIES}

Generator = Callable[[np.random.Generator], Any]


@dataclass(frozen=True)
class Task:
    name: str
    index: int
    brief: str
    reference: Callable[[Any], str]
    reference_source: str
    seed_solution: str
    families: tuple[Generator, ...]


@dataclass(frozen=True)
class Draw:
    family: int
    seed: int
    value: Any
    expected: str

    @property
    def case(self) -> str:
        return family_case(self.family)


def family_case(index: int) -> str:
    return f"family{index:02d}"


def draw_input(task: Task, family: int, seed: int) -> Any:
    if not 0 <= family < len(task.families):
        raise ValueError(f"family must be in [0, {len(task.families)}), got {family}")
    rng = np.random.default_rng([410, task.index, int(family), int(seed)])
    return task.families[family](rng)


def make_draw(task: Task, family: int, seed: int) -> Draw:
    value = draw_input(task, family, seed)
    return Draw(int(family), int(seed), value, task.reference(value))


def make_draws(task: Task, families: tuple[int, ...], seeds: tuple[int, ...]) -> list[Draw]:
    return [make_draw(task, family, seed) for family in families for seed in seeds]


def fixed_draws(task: Task) -> list[tuple[int, int, Any, str]]:
    """The fixed 600-draw task quality sample: every family x FIXED_SEEDS."""
    out = []
    for family in range(len(task.families)):
        for seed in FIXED_SEEDS:
            x = draw_input(task, family, seed)
            out.append((family, seed, x, task.reference(x)))
    return out


def _const(value: Any) -> Generator:
    def gen(rng: np.random.Generator) -> Any:
        del rng
        return value

    return gen


def _randint(lo: int, hi: int) -> Generator:
    def gen(rng: np.random.Generator) -> int:
        return int(rng.integers(lo, hi + 1))

    return gen


def _choose(options: list[Any]) -> Generator:
    def gen(rng: np.random.Generator) -> Any:
        return options[int(rng.integers(0, len(options)))]

    return gen


# --------------------------------------------------------------------------------------------- format_duration

FORMAT_REFERENCE_SOURCE = '''def solve(x):
    """Format a nonnegative whole number of seconds as an English duration."""
    assert isinstance(x, int) and not isinstance(x, bool)
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    parts = []
    rest = x
    # Days are the largest unit; every nonzero smaller unit is kept.
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        count, rest = divmod(rest, size)
        if count:
            suffix = "" if count == 1 else "s"
            parts.append(f"{count} {name}{suffix}")
    if not parts:
        return "0 seconds"
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]
'''

FORMAT_SEED_SOURCE = '''def solve(x):
    """Format seconds as hours, minutes and seconds."""
    assert isinstance(x, int)
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"
    hours, rest = divmod(x, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = []
    # Naive rule: unit names are always plural and days are not handled.
    if hours:
        parts.append(f"{hours} hours")
    if minutes:
        parts.append(f"{minutes} minutes")
    if seconds:
        parts.append(f"{seconds} seconds")
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]
'''


def format_duration_reference(x: Any) -> str:
    assert isinstance(x, int) and not isinstance(x, bool)
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    parts = []
    rest = x
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        count, rest = divmod(rest, size)
        if count:
            suffix = "" if count == 1 else "s"
            parts.append(f"{count} {name}{suffix}")
    if not parts:
        return "0 seconds"
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _format_combo(hours: int, minutes: int, seconds: int) -> int:
    return hours * 3600 + minutes * 60 + seconds


def _format_random_combo(include_days: bool = False) -> Generator:
    def gen(rng: np.random.Generator) -> int:
        days = int(rng.integers(0, 3)) if include_days else 0
        hours = int(rng.integers(0, 5))
        minutes = int(rng.integers(0, 6))
        seconds = int(rng.integers(0, 60))
        return days * 86400 + _format_combo(hours, minutes, seconds)

    return gen


_FORMAT_BASE: tuple[Generator, ...] = (
    _const(0),
    _randint(2, 19),
    _randint(20, 59),
    _choose([2, 3, 4, 5, 17, 29, 43, 58]),
    _randint(2, 59),
    _choose([2, 7, 11, 23, 37, 59]),
    _choose([120, 180, 300, 600, 1500, 3000]),
    _randint(120, 3540),
    _choose([7200, 10800, 18000, 36000, 64800]),
    _randint(7200, 82800),
    _choose([2 * 3600 + 5 * 60, 3 * 3600 + 17 * 60, 5 * 3600 + 41 * 60]),
    _choose([2 * 3600 + 7, 4 * 3600 + 19, 6 * 3600 + 43]),
    _choose([2 * 60 + 5, 7 * 60 + 11, 13 * 60 + 37, 29 * 60 + 53]),
    _choose([2 * 3600 + 5 * 60 + 7, 3 * 3600 + 11 * 60 + 13, 4 * 3600 + 17 * 60 + 19]),
    _choose([5 * 3600 + 23 * 60 + 29, 7 * 3600 + 31 * 60 + 37, 11 * 3600 + 41 * 60 + 43]),
    _choose([2 * 60 + 3, 5 * 60 + 7, 11 * 60 + 13, 23 * 60 + 29]),
    _choose([2 * 3600 + 3 * 60, 5 * 3600 + 7 * 60, 11 * 3600 + 13 * 60]),
    _choose([2 * 3600 + 3, 5 * 3600 + 7, 11 * 3600 + 13]),
    _choose([3 * 3600 + 4 * 60 + 5, 6 * 3600 + 7 * 60 + 8, 9 * 3600 + 10 * 60 + 11]),
    _choose([13 * 3600 + 14 * 60 + 15, 16 * 3600 + 17 * 60 + 18, 19 * 3600 + 20 * 60 + 21]),
    _choose([122, 183, 244, 305, 366, 427]),
    _choose([7202, 10803, 14404, 18005]),
    _choose([7262, 10863, 14464, 18065]),
    _choose([7322, 10923, 14524, 18125]),
    _const(1),
    _const(60),
    _const(3600),
    _choose([61, 119, 121, 179, 181]),
    _choose([3601, 3660, 3661, 7199]),
    _choose([3661, 3725, 7261, 7325]),
    _choose([1 * 3600 + 2 * 60, 2 * 3600 + 1 * 60, 1 * 3600 + 1 * 60]),
    _choose([1 * 3600 + 2, 2 * 3600 + 1, 1 * 3600 + 1]),
    _choose([60 + 1, 120 + 1, 180 + 1]),
    _choose([3600 + 60 + 1, 7200 + 120 + 1]),
    _const(86400),
    _const(2 * 86400),
    _randint(3 * 86400, 7 * 86400),
    _choose([86400 + 1, 86400 + 60, 86400 + 3600]),
    _choose([86400 + 3600 + 60 + 1, 2 * 86400 + 7200 + 120 + 2]),
    _choose([2 * 86400 + 1, 3 * 86400 + 60, 4 * 86400 + 3600]),
    _format_random_combo(include_days=True),
    _format_random_combo(include_days=True),
    _format_random_combo(include_days=True),
    _choose([90061, 93661, 173261]),
    _choose([180002, 259203, 345604]),
    _choose([86401, 172861, 259321]),
    _choose([1, 60, 3600, 86400]),
    _choose([61, 3661, 90061]),
    _choose([119, 3599, 86399]),
    _choose([121, 7321, 176461]),
    _format_random_combo(include_days=False),
    _format_random_combo(include_days=False),
    _format_random_combo(include_days=True),
    _choose([2, 61, 3602, 86402]),
    _choose([3, 121, 7203, 172803]),
    _choose([5, 181, 10805, 259205]),
    _choose([7, 241, 14407, 345607]),
    _choose([11, 301, 18011, 432011]),
    _choose([13, 361, 21613, 518413]),
    _choose([17, 421, 25217, 604817]),
)

_FORMAT_ORDER = (57, 25, 58, 52, 59, 47, 32, 19, 5, 18, 6, 22, 2, 31, 12, 45, 39, 7, 51, 3,
                  30, 50, 20, 36, 27, 23, 38, 0, 16, 28, 54, 15, 17, 8, 34, 14, 43, 33, 55, 4,
                  42, 44, 37, 53, 40, 26, 24, 49, 9, 35, 48, 29, 1, 10, 13, 56, 41, 46, 21, 11)
FORMAT_FAMILIES: tuple[Generator, ...] = tuple(_FORMAT_BASE[i] for i in _FORMAT_ORDER)

FORMAT_BRIEF = """Write Python source for `solve(x)`. x is a nonnegative integer number of seconds. Return an English duration using days, hours, minutes and seconds. Use singular unit names for exactly 1 and plural names otherwise. Join two parts with " and "; join three or more parts with commas except no comma before "and". Examples: 0 -> "0 seconds", 3661 -> "1 hour, 1 minute and 1 second", 90061 -> "1 day, 1 hour, 1 minute and 1 second". Validate the input. Return the whole revised function in one fenced python block."""


# -------------------------------------------------------------------------------------------------- title_case

TITLE_REFERENCE_SOURCE = '''def solve(x):
    """Format an English title with small words, hyphens and acronyms."""
    assert isinstance(x, str)
    import re

    small = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of", "on", "or", "so", "the", "to", "up", "yet"}
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    raw_words = x.split()
    if not raw_words:
        return ""

    def one_part(part, force):
        upper = part.upper()
        lower = part.lower()
        if upper in acronyms:
            return upper
        if lower in small and not force:
            return lower
        return part[:1].upper() + part[1:].lower()

    out = []
    for i, raw in enumerate(raw_words):
        match = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)([^A-Za-z0-9]*)$", raw)
        if not match:
            out.append(raw[:1].upper() + raw[1:].lower())
            continue
        lead, core, tail = match.groups()
        force = i == 0 or i == len(raw_words) - 1 or (i > 0 and raw_words[i - 1].endswith(":"))
        pieces = core.split("-")
        fixed = []
        # Small hyphen parts stay lowercase unless they open or close the hyphenated word.
        for j, part in enumerate(pieces):
            part_force = force if len(pieces) == 1 else (j == 0 or j == len(pieces) - 1)
            fixed.append(one_part(part, part_force))
        out.append(lead + "-".join(fixed) + tail)
    return " ".join(out)
'''

TITLE_SEED_SOURCE = '''def solve(x):
    """Format text as a title."""
    assert isinstance(x, str)
    # Naive rule: Python's title method is treated as the complete style rule.
    return " ".join(x.split()).title()
'''


def title_case_reference(x: Any) -> str:
    assert isinstance(x, str)
    import re

    small = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of", "on", "or", "so", "the", "to", "up", "yet"}
    acronyms = {"NASA", "API", "FBI", "CIA", "HTML", "HTTP", "SQL", "GPU", "CPU", "USA", "NATO"}
    raw_words = x.split()
    if not raw_words:
        return ""

    def one_part(part: str, force: bool) -> str:
        upper = part.upper()
        lower = part.lower()
        if upper in acronyms:
            return upper
        if lower in small and not force:
            return lower
        return part[:1].upper() + part[1:].lower()

    out = []
    for i, raw in enumerate(raw_words):
        match = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)([^A-Za-z0-9]*)$", raw)
        if not match:
            out.append(raw[:1].upper() + raw[1:].lower())
            continue
        lead, core, tail = match.groups()
        force = i == 0 or i == len(raw_words) - 1 or (i > 0 and raw_words[i - 1].endswith(":"))
        pieces = core.split("-")
        fixed = []
        for j, part in enumerate(pieces):
            part_force = force if len(pieces) == 1 else (j == 0 or j == len(pieces) - 1)
            fixed.append(one_part(part, part_force))
        out.append(lead + "-".join(fixed) + tail)
    return " ".join(out)


TITLE_WORDS = ["silver", "quantum", "northern", "hidden", "rapid", "magnetic", "ancient", "modular", "luminous", "granite"]
TITLE_LONG = ["photosynthesis", "transcontinental", "microarchitecture", "reverberation", "institutional"]
TITLE_ACRONYMS = ["NASA", "API", "SQL", "GPU", "HTTP", "NATO"]
TITLE_HYPHEN = ["state-of-the-art", "end-to-end", "end-to-end", "north-by-northwest", "feed-forward"]


def _title_pattern(pattern: str) -> Generator:
    def gen(rng: np.random.Generator) -> str:
        out = []
        for tok in pattern.split():
            if tok == "W":
                out.append(TITLE_WORDS[int(rng.integers(0, len(TITLE_WORDS)))])
            elif tok == "L":
                out.append(TITLE_LONG[int(rng.integers(0, len(TITLE_LONG)))])
            elif tok == "S":
                out.append(["a", "and", "of", "the", "in", "on", "for", "to"][int(rng.integers(0, 8))])
            elif tok == "A":
                out.append(TITLE_ACRONYMS[int(rng.integers(0, len(TITLE_ACRONYMS)))])
            elif tok == "H":
                out.append(TITLE_HYPHEN[int(rng.integers(0, len(TITLE_HYPHEN)))])
            elif tok == "M":
                w = TITLE_WORDS[int(rng.integers(0, len(TITLE_WORDS)))]
                out.append(w.upper() if rng.integers(0, 2) else w)
            else:
                out.append(tok)
        return " ".join(out)

    return gen


_TITLE_BASE: tuple[Generator, ...] = tuple([_title_pattern(p) for p in [
    "W W", "W W W", "M W", "W M W", "L W", "W L", "W W L", "L W W", "W W W W", "M L W",
    "W W river", "W granite W", "river W", "W silver", "modular W", "W magnetic", "hidden W river", "W rapid W",
    "ancient W", "luminous W W", "W of the W", "L M W", "M W L",
    "W S W", "W S W W", "S W W", "W W S", "the W S W", "W and the W", "W of W", "W in the W", "the W of W",
    "W on the W", "a W and a W", "W for the W", "W to the W", "and W W", "W W and", "the W", "W the",
    "A W", "W A", "nasa W", "W nasa W", "api W W", "W sql", "gpu W", "W http W", "nato W river", "W A W",
    "H W", "W H", "state-of-the-art W", "end-to-end W", "W feed-forward", "north-by-northwest W",
    "W state-of-the-art W", "W end-to-end W", "H S W", "A H W",
]])

_TITLE_ORDER = (7, 46, 45, 15, 30, 44, 54, 32, 49, 10, 24, 42, 52, 6, 4, 3, 28, 22, 14, 18,
                13, 21, 34, 31, 11, 37, 33, 51, 8, 43, 25, 41, 48, 9, 16, 40, 35, 20, 47, 1,
                0, 57, 38, 58, 5, 23, 19, 55, 53, 56, 12, 17, 59, 29, 26, 2, 36, 50, 39, 27)
TITLE_FAMILIES: tuple[Generator, ...] = tuple(_TITLE_BASE[i] for i in _TITLE_ORDER)

TITLE_BRIEF = """Write Python source for `solve(x)`. x is a title string. Collapse whitespace to single spaces. Capitalize the first and last word and every principal word. Keep these small words lowercase unless first, last, or immediately after a colon: a, an, and, as, at, but, by, for, in, nor, of, on, or, so, the, to, up, yet. In a hyphenated word, capitalize the first and last part and apply the same small-word rule inside. Render NASA, API, FBI, CIA, HTML, HTTP, SQL, GPU, CPU, USA and NATO uppercase. Preserve attached punctuation. Validate the input. Return the whole revised function in one fenced python block."""


# --------------------------------------------------------------------------------------------------- wrap_text

WRAP_REFERENCE_SOURCE = '''def solve(x):
    """Wrap text greedily to a positive integer width."""
    assert isinstance(x, tuple) and len(x) == 2
    text, width = x
    assert isinstance(text, str) and isinstance(width, int) and not isinstance(width, bool)
    if width <= 0:
        raise ValueError("width must be positive")
    words = text.split()
    if not words:
        return ""

    def hard_chunks(word):
        return [word[i:i + width] for i in range(0, len(word), width)]

    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        atoms = []
        start = 0
        # Existing hyphens are legal break points before a hard character split.
        for i, ch in enumerate(word):
            if ch == "-" and i + 1 < len(word):
                atoms.append(word[start:i + 1])
                start = i + 1
        atoms.append(word[start:])
        for atom in atoms:
            if atom:
                pieces.extend(hard_chunks(atom))
    lines = []
    current = ""
    for piece in pieces:
        trial = piece if not current else current + " " + piece
        if len(trial) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = piece
    if current:
        lines.append(current)
    return "\\n".join(lines)
'''

WRAP_SEED_SOURCE = '''def solve(x):
    """Wrap text with a fixed display width."""
    assert isinstance(x, tuple) and len(x) == 2
    text, width = x
    assert isinstance(text, str) and isinstance(width, int)
    if width <= 0:
        raise ValueError("width must be positive")
    import textwrap

    # Naive rule: every input is wrapped as if the requested width were 20.
    return textwrap.fill(" ".join(text.split()), width=20)
'''


def wrap_text_reference(x: Any) -> str:
    assert isinstance(x, tuple) and len(x) == 2
    text, width = x
    assert isinstance(text, str) and isinstance(width, int) and not isinstance(width, bool)
    if width <= 0:
        raise ValueError("width must be positive")
    words = text.split()
    if not words:
        return ""

    def hard_chunks(word: str) -> list[str]:
        return [word[i:i + width] for i in range(0, len(word), width)]

    pieces = []
    for word in words:
        if len(word) <= width:
            pieces.append(word)
            continue
        atoms = []
        start = 0
        for i, ch in enumerate(word):
            if ch == "-" and i + 1 < len(word):
                atoms.append(word[start:i + 1])
                start = i + 1
        atoms.append(word[start:])
        for atom in atoms:
            if atom:
                pieces.extend(hard_chunks(atom))
    lines = []
    current = ""
    for piece in pieces:
        trial = piece if not current else current + " " + piece
        if len(trial) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = piece
    if current:
        lines.append(current)
    return "\n".join(lines)


WRAP_SIMPLE = [
    "the quiet river carries silver stones through the narrow valley",
    "a modular engine turns small gears inside the bright machine",
    "hidden gardens keep their green lanterns burning after dusk",
    "rapid currents move under granite bridges beside the old mill",
    "luminous clouds gather over northern hills before the rain",
]


def _wrap_choice(width: int, texts: list[str], extra_widths: list[int] | None = None) -> Generator:
    widths = [width] if extra_widths is None else extra_widths

    def gen(rng: np.random.Generator) -> tuple[str, int]:
        text = texts[int(rng.integers(0, len(texts)))]
        w = widths[int(rng.integers(0, len(widths)))]
        if rng.integers(0, 4) == 0:
            text = "  " + text.replace(" ", "  ", 1)
        return text, w

    return gen


def _wrap_long(widths: list[int], hyphenated: bool = False) -> Generator:
    plain = ["supercalifragilisticexpialidocious", "microarchitecturephotosynthesis", "transcontinentalreverberation"]
    hyph = ["state-of-the-art-microarchitecture", "transcontinental-end-to-end-system", "photosynthesis-feed-forward-network"]

    def gen(rng: np.random.Generator) -> tuple[str, int]:
        bank = hyph if hyphenated else plain
        stem = bank[int(rng.integers(0, len(bank)))]
        lead = WRAP_SIMPLE[int(rng.integers(0, len(WRAP_SIMPLE)))].split()[0]
        return f"{lead} {stem} and small stones", widths[int(rng.integers(0, len(widths)))]

    return gen


_WRAP_BASE: tuple[Generator, ...] = (
    *[_wrap_choice(20, WRAP_SIMPLE) for _ in range(16)],
    *[_wrap_choice(20, WRAP_SIMPLE, [20]) for _ in range(4)],
    *[_wrap_choice(12, WRAP_SIMPLE) for _ in range(5)],
    *[_wrap_choice(16, WRAP_SIMPLE) for _ in range(5)],
    *[_wrap_choice(24, WRAP_SIMPLE) for _ in range(5)],
    *[_wrap_choice(30, WRAP_SIMPLE) for _ in range(5)],
    *[_wrap_long([20]) for _ in range(4)],
    *[_wrap_long([12, 16, 24]) for _ in range(5)],
    *[_wrap_long([20], hyphenated=True) for _ in range(4)],
    *[_wrap_long([12, 16, 24, 30], hyphenated=True) for _ in range(5)],
    _const(("", 20)),
    _const(("one", 20)),
)

_WRAP_ORDER = (42, 4, 41, 24, 13, 22, 35, 51, 49, 59, 14, 52, 7, 55, 56, 38, 17, 12, 15, 47,
               16, 23, 2, 21, 18, 1, 37, 45, 34, 3, 31, 46, 26, 25, 20, 39, 9, 36, 57, 8,
               48, 33, 11, 6, 29, 27, 10, 44, 19, 28, 30, 50, 32, 54, 43, 58, 40, 0, 53, 5)
WRAP_FAMILIES: tuple[Generator, ...] = tuple(_WRAP_BASE[i] for i in _WRAP_ORDER)

WRAP_BRIEF = """Write Python source for `solve(x)`. x is the pair `(text, width)`, where text is a string and width is a positive integer. Collapse whitespace. Pack words greedily into lines of at most width characters, separated by single spaces inside a line and newline characters between lines. A word longer than width is split: existing hyphens are legal break points first, with the hyphen kept at the end of its piece; pieces still too long are hard-split every width characters. Validate the input. Return the whole revised function in one fenced python block."""


TASKS: dict[str, Task] = {
    "format_duration": Task("format_duration", 0, FORMAT_BRIEF, format_duration_reference, FORMAT_REFERENCE_SOURCE,
                            FORMAT_SEED_SOURCE, FORMAT_FAMILIES),
    "title_case": Task("title_case", 1, TITLE_BRIEF, title_case_reference, TITLE_REFERENCE_SOURCE,
                       TITLE_SEED_SOURCE, TITLE_FAMILIES),
    "wrap_text": Task("wrap_text", 2, WRAP_BRIEF, wrap_text_reference, WRAP_REFERENCE_SOURCE,
                      WRAP_SEED_SOURCE, WRAP_FAMILIES),
}

for _task in TASKS.values():
    if len(_task.families) != 60:
        raise RuntimeError(f"{_task.name} has {len(_task.families)} families, expected 60")
