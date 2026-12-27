"""Unit tests for the entity resolver logic (threshold and decide function)."""
import pytest
from app.services.resolver import decide, normalise_unit, parse_qty, _normalise


def make_candidate(id: int, name: str, score: float) -> dict:
    return {"id": id, "name": name, "score": score, "stock_qty": 10, "price_paise": 1000, "unit": "kg"}


class TestDecide:
    def test_resolved_single_clear_match(self):
        cands = [make_candidate(1, "Rice", 0.80)]
        res = decide(cands)
        assert res.status == "resolved"
        assert res.match["id"] == 1

    def test_resolved_with_sufficient_margin(self):
        cands = [make_candidate(1, "Rice", 0.75), make_candidate(2, "Raisins", 0.50)]
        res = decide(cands)
        assert res.status == "resolved"
        assert res.match["id"] == 1

    def test_ambiguous_when_margin_too_small(self):
        cands = [make_candidate(1, "Rice", 0.70), make_candidate(2, "Ragi", 0.65)]
        res = decide(cands)
        assert res.status == "ambiguous"

    def test_not_found_below_floor(self):
        cands = [make_candidate(1, "Rice", 0.20)]
        res = decide(cands)
        assert res.status == "not_found"

    def test_not_found_empty(self):
        res = decide([])
        assert res.status == "not_found"

    def test_context_boost_promotes_candidate(self):
        # Without boost, first candidate wins; with boost, second gets pushed up
        cands = [
            make_candidate(1, "Rice", 0.60),
            make_candidate(2, "Ragi", 0.58),  # close score
        ]
        # With context on id=2, margin may flip
        res = decide(cands, context_ids={2})
        # After boost, id=2 score becomes 0.68, id=1 is 0.60, margin 0.08 < 0.15
        assert res.status == "ambiguous"


class TestNormalise:
    def test_lowercases(self):
        assert _normalise("CHAWAL") == "chawal"

    def test_collapses_vowels(self):
        assert _normalise("chaawal") == "chawal"

    def test_strips_fillers(self):
        assert "wala" not in _normalise("atta wala")

    def test_strips_punctuation(self):
        assert _normalise("rice, flour") == "rice flour"


class TestNormaliseUnit:
    def test_kilo_to_kg(self):
        assert normalise_unit("kilo") == "kg"

    def test_liter_to_litre(self):
        assert normalise_unit("liter") == "litre"

    def test_pkt_to_packet(self):
        assert normalise_unit("pkt") == "packet"

    def test_unknown_passthrough(self):
        assert normalise_unit("piece") == "piece"


class TestParseQty:
    def test_float(self):
        assert parse_qty(2.5) == 2.5

    def test_int(self):
        assert parse_qty(3) == 3.0

    def test_aadha(self):
        assert parse_qty("aadha") == 0.5

    def test_dedh(self):
        assert parse_qty("dedh") == 1.5

    def test_dhai(self):
        assert parse_qty("dhai") == 2.5

    def test_string_number(self):
        assert parse_qty("4") == 4.0


@pytest.mark.parametrize("qty", [None, False, -1, 0, "unknown", "nan", "inf", 0.0001])
def test_invalid_quantities_never_default_to_one(qty):
    with pytest.raises(ValueError):
        parse_qty(qty)
