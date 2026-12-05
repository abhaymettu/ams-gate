def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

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

    days, rest = divmod(x, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)

    parts = []
    for amount, name in ((days, "day"), (hours, "hour"),
                         (minutes, "minute"), (seconds, "second")):
        if amount:
            label = name if amount == 1 else name + "s"
            parts.append(f"{amount} {label}")

    if len(parts) <= 2:
        return " and ".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]