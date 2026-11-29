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
