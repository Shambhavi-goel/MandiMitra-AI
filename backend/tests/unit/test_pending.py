"""Unit tests for pending action fingerprinting."""
import pytest
from app.services.pending import compute_fingerprint


class TestFingerprint:
    def test_same_payload_same_hash(self):
        a = compute_fingerprint("sale", {"customer_id": 1, "total_paise": 10000})
        b = compute_fingerprint("sale", {"customer_id": 1, "total_paise": 10000})
        assert a == b

    def test_different_type_different_hash(self):
        a = compute_fingerprint("sale", {"customer_id": 1, "total_paise": 10000})
        b = compute_fingerprint("repayment", {"customer_id": 1, "total_paise": 10000})
        assert a != b

    def test_different_amounts_different_hash(self):
        a = compute_fingerprint("sale", {"total_paise": 10000})
        b = compute_fingerprint("sale", {"total_paise": 20000})
        assert a != b

    def test_hash_is_32_chars(self):
        h = compute_fingerprint("sale", {})
        assert len(h) == 32


def test_repayment_fingerprint_ignores_changed_balance():
    first = {"customer_id": 2, "amount_paise": 30000, "balance_before_paise": 75000}
    second = {**first, "balance_before_paise": 45000}
    assert compute_fingerprint("repayment", first) == compute_fingerprint("repayment", second)


def test_sale_fingerprint_ignores_item_order():
    a = {"product_id": 1, "qty": 2, "price_paise": 100}
    b = {"product_id": 2, "qty": 1, "price_paise": 200}
    assert compute_fingerprint("sale", {"items": [a, b]}) == compute_fingerprint("sale", {"items": [b, a]})
