def solve(x):
    """Format a nonnegative number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Zero-valued units are omitted,
    singular names are used for exactly 1, and the parts are joined with
    commas and a final " and " (no comma before "and").

    Raises TypeError for non-int input (including bool) and ValueError
    for negative input.
    """
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    remaining = x
    parts = []
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        count, remaining = divmod(remaining, size)
        if count:
            label = name if count == 1 else name + "s"
            parts.append(f"{count} {label}")

    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]