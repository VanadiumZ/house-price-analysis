"""Pre-registered Airbnb host portfolio size categories."""

import math


def parse_host_count(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or number < 1 or not number.is_integer():
        return None
    return int(number)


def label_host_scale(value: object) -> str:
    """S=1; M=2...4; P>=5; unknown if source count is invalid."""
    count = parse_host_count(value)
    if count is None:
        return "unknown"
    if count == 1:
        return "S"
    if count <= 4:
        return "M"
    return "P"
