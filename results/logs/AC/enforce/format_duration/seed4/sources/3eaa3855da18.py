def solve(x):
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
