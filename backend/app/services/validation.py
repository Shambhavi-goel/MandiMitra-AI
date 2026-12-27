"""Shared retail input validation; money is always integer paise."""
from decimal import Decimal, InvalidOperation


def to_paise(value: object) -> int:
    if isinstance(value, bool):
        raise ValueError("Invalid amount")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > 50000:
            raise ValueError("Amount must be between Rs 0 and Rs 50,000")
        paise = amount * 100
        if paise != paise.to_integral_value():
            raise ValueError("Amount must have at most two decimal places")
        return int(paise)
    except (InvalidOperation, TypeError):
        raise ValueError("Invalid amount") from None
