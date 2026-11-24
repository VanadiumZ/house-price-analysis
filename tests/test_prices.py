import math

import pytest

from airbnbstudy.prices import parse_local_price


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$1,299.00", 1299.0),
        ("£120.50", 120.5),
        ("¥13,400", 13400.0),
        ("฿1,250", 1250.0),
        ("AUD 200.00", 200.0),
        ("0", 0.0),
        (123, 123.0),
        ("", None),
        ("N/A", None),
        ("not a price", None),
        ("-25", None),
        (float("nan"), None),
        (math.inf, None),
    ],
)
def test_price_parsing(raw, expected):
    assert parse_local_price(raw) == expected
