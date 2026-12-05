def solve(x):
    """Format a nonnegative integer number of seconds as an English duration."""
    if isinstance(x, bool) or not isinstance(x, int):
        raise TypeError("seconds must be an int")
    if x < 0:
        raise ValueError("seconds must be nonnegative")
    if x == 0:
        return "0 seconds"

    units = (("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1))
    parts = []
    remainder = x
    for name, size in units:
        count, remainder = divmod(remainder, size)
        if count:
            label = name if count == 1 else name + "s"
            parts.append(f"{count} {label}")

    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]