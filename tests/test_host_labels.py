import pytest

from airbnbstudy.host_labels import label_host_scale, parse_host_count


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1, "S"), ("1.0", "S"), ("2", "M"), (4, "M"), (5, "P"), (200, "P"),
     (0, "unknown"), (-1, "unknown"), ("1.5", "unknown"),
     ("", "unknown"), (None, "unknown"), (True, "unknown")],
)
def test_label(value, expected):
    assert label_host_scale(value) == expected


def test_host_count_cannot_be_fractional():
    assert parse_host_count("4.1") is None
