"""Unit tests for reorder formula (pure logic, no DB)."""
import math
import pytest


def compute_reorder_qty(
    current_stock: float,
    sold_7d: float,
    threshold: float,
    lead_time_days: int,
    lot_size: float,
) -> float:
    """Mirror of the formula in procurement.py."""
    daily_velocity = sold_7d / 7 if sold_7d > 0 else 0.1
    cover_days = lead_time_days + 3
    target_stock = daily_velocity * cover_days + threshold
    raw_qty = max(0, target_stock - current_stock)
    if lot_size > 0:
        return math.ceil(raw_qty / lot_size) * lot_size
    return math.ceil(raw_qty)


class TestReorderFormula:
    def test_basic_reorder(self):
        qty = compute_reorder_qty(
            current_stock=5, sold_7d=28, threshold=15, lead_time_days=2, lot_size=10
        )
        # daily_velocity=4, cover_days=5, target=4*5+15=35, raw=35-5=30, ceil(30/10)*10=30
        assert qty == 30

    def test_rounds_up_to_lot_size(self):
        qty = compute_reorder_qty(
            current_stock=10, sold_7d=14, threshold=10, lead_time_days=2, lot_size=25
        )
        # daily=2, cover=5, target=2*5+10=20, raw=20-10=10, ceil(10/25)*25=25
        assert qty == 25

    def test_no_stock_needed_when_above_threshold(self):
        qty = compute_reorder_qty(
            current_stock=50, sold_7d=7, threshold=5, lead_time_days=2, lot_size=10
        )
        # daily=1, cover=5, target=1*5+5=10, raw=max(0,10-50)=0, ceil(0/10)*10=0
        assert qty == 0

    def test_minimum_one_lot_when_stock_zero(self):
        qty = compute_reorder_qty(
            current_stock=0, sold_7d=0, threshold=5, lead_time_days=2, lot_size=10
        )
        # daily=0.1, cover=5, target=0.1*5+5=5.5, raw=5.5-0=5.5, ceil(5.5/10)*10=10
        assert qty == 10
