import pytest
from app.services.validation import to_paise


@pytest.mark.parametrize("value,expected", [("12.34", 1234), (0.1, 10), (300, 30000), (0, 0)])
def test_exact_paise(value, expected):
    assert to_paise(value) == expected


@pytest.mark.parametrize("value", [-1, "NaN", "Infinity", False, "1.005", 50001, None])
def test_invalid_amount(value):
    with pytest.raises(ValueError):
        to_paise(value)
