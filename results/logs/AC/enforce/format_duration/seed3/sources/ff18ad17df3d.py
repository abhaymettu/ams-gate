def solve(x):
    """Format a nonnegative integer number of seconds as an English duration.

    Uses days, hours, minutes and seconds. Units with a count of exactly 1
    take the singular form; all others take the plural. Two parts are joined
    with " and ". Three or more parts are joined with ", " except that the
    last part is joined with " and " and no comma. Zero-valued units are
    omitted, and 0 returns "0 seconds".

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

    def unit(n, name):
        return f"{n} {name}" if n == 1 else f"{n} {name}s"

    parts = []
    if days:
        parts.append(unit(days, "day"))
    if hours:
        parts.append(unit(hours, "hour"))
    if minutes:
        parts.append(unit(minutes, "minute"))
    if seconds:
        parts.append(unit(seconds, "second"))

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] + " and " + parts[1]
    return ", ".join(parts[:-1]) + " and " + parts[-1]