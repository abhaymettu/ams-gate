def solve(x):
    """Format a nonnegative int number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Zero units are omitted, a zero
    input returns "0 seconds", and singular unit names are used only when
    the count is exactly 1. Two parts are joined with " and ", and three or
    more are joined with ", " except before the final part, which uses " and ".

    Raises TypeError for non-int input (including bool) and ValueError for
    negative input.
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
    for count, unit in ((days, "day"), (hours, "hour"), (minutes, "minute"), (seconds, "second")):
        if count:
            name = unit if count == 1 else unit + "s"
            parts.append(f"{count} {name}")

    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]