"""Price parsing; currencies are NEVER inferred from export symbols."""

import math
import re

# Inside Airbnb uses an export '$' marker even when the city currency is not USD.
_PRICE = re.compile(r"^\s*(?:[$€£¥₹฿]|USD|GBP|AUD|THB|JPY|EUR|TWD)?\s*"
                    r"((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*$", re.I)


def parse_local_price(value: object) -> float | None:
    """Parse a nonnegative numeric advertised price; None for null/malformed/negative values.

    Zero is returned as 0.0 so audit can distinguish parsed-zero from missing;
    estimation must later filter price > 0.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    s = str(value).replace("\u00a0", " ").strip()
    if not s or s.lower() in {"nan", "none", "null", "na", "n/a"}:
        return None
    match = _PRICE.fullmatch(s)
    if not match:
        return None
    value_number = float(match.group(1).replace(",", ""))
    return value_number if math.isfinite(value_number) else None
