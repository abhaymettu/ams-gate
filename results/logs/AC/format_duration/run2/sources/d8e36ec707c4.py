def solve(x):
    """Format a nonnegative number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Units with a zero count are
    omitted, except that 0 seconds is returned as "0 seconds". Unit names
    are singular for exactly 1 and plural otherwise. Two parts are joined
    with " and "; three or more are joined with commas, with no comma
    before "and".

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
    for count, name in (
        (days, "day"),
        (hours, "hour"),
        (minutes, "minute"),
        (seconds, "second"),
    ):
        if count:
            unit = name if count == 1 else name + "s"
            parts.append(f"{count} {unit}")

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]