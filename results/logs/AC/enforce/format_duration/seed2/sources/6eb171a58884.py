def solve(x):
    """Format a nonnegative integer number of seconds as an English duration."""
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
    for count, unit in (
        (days, "day"),
        (hours, "hour"),
        (minutes, "minute"),
        (seconds, "second"),
    ):
        if count:
            name = unit if count == 1 else unit + "s"
            parts.append(f"{count} {name}")

    # One or two parts: "A" or "A and B". Three or more: "A, B and C".
    if len(parts) <= 2:
        return " and ".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]