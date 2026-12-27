"""Entity resolution for products and customers using pg_trgm fuzzy matching."""
from __future__ import annotations

import re
import math
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from psycopg import AsyncConnection

from app.config import settings
from app.voice.retail_vocab import product_query, READ_ONLY_REPAIRS

ACCEPT_THRESHOLD = 0.55
MARGIN = 0.15
FLOOR = 0.30
CONTEXT_BOOST = 0.10


@dataclass
class Resolution:
    status: str  # 'resolved' | 'ambiguous' | 'not_found'
    match: dict[str, Any] | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)


def _normalise(text: str) -> str:
    """Lowercase, strip punctuation, collapse repeated vowels, drop Hindi fillers."""
    t = text.lower().strip()
    t = "".join(ch if ch.isalnum() or ch.isspace() or unicodedata.category(ch).startswith("M") else " " for ch in t)
    # Collapse repeated vowels: chaawal -> chawal
    t = re.sub(r"([aeiou])\1+", r"\1", t)
    # Drop common fillers
    for filler in ("wala", "wale", "wali", "ka", "ke", "ki", "bhai", "ji", "ek", "do", "teen"):
        t = re.sub(rf"\b{filler}\b", "", t)
    return re.sub(r"\s+", " ", t).strip()


def decide(candidates: list[dict], context_ids: set[int] | None = None) -> Resolution:
    if not candidates:
        return Resolution("not_found")

    # Apply context boost
    if context_ids:
        candidates = [
            {**c, "score": min(1.0, c["score"] + CONTEXT_BOOST)}
            if c["id"] in context_ids and FLOOR <= c["score"] < ACCEPT_THRESHOLD
            else c
            for c in candidates
        ]

    candidates = sorted(candidates, key=lambda x: x["score"], reverse=True)
    top = candidates[0]

    if top["score"] < FLOOR:
        return Resolution("not_found", candidates=candidates[:3])

    if top["score"] >= ACCEPT_THRESHOLD:
        if len(candidates) == 1 or (top["score"] - candidates[1]["score"]) >= MARGIN:
            return Resolution("resolved", match=top, candidates=candidates[:3])

    return Resolution("ambiguous", candidates=candidates[:3])


async def resolve_product(
    conn: AsyncConnection,
    query: str,
    context_ids: set[int] | None = None,
    shop_id: int | None = None,
    *,
    read_only: bool = False,
) -> Resolution:
    shop = shop_id or settings.shop_id
    cleaned = product_query(query, read_only=read_only)
    # Unclear observed ASR error cannot be used to propose a write. Return
    # clarification rather than let a fuzzy match guess the item.
    if not read_only and cleaned in READ_ONLY_REPAIRS:
        return Resolution("not_found")
    q = _normalise(cleaned)

    # Generic categories with multiple brands must remain ambiguous, even when
    # one brand happens to own the short alias "atta" or "tel".
    category = ("%wheat flour%" if q in {"atta", "ata", "flour", "wheat flour", "gehu atta", "gehu ata"}
                else "%oil%" if q in {"oil", "tel"} else None)
    if category:
        category_rows = await conn.execute(
            """SELECT id, name, unit, price_paise, stock_qty, reorder_threshold,
                      supplier_id, cost_paise, 1.0 AS score
                 FROM products WHERE shop_id = %s AND lower(name) LIKE %s
                 ORDER BY name LIMIT 5""",
            (shop, category),
        )
        category_candidates = [dict(r) for r in await category_rows.fetchall()]
        if len(category_candidates) > 1:
            return Resolution("ambiguous", candidates=category_candidates)

    rows = await conn.execute(
        """
        SELECT p.id, p.name, p.unit, p.price_paise, p.stock_qty,
               p.reorder_threshold, p.supplier_id, p.cost_paise,
               GREATEST(
                   similarity(lower(p.name), %(q)s),
                   similarity(regexp_replace(lower(p.name), %(vowels)s, %(replacement)s, 'g'), %(q)s),
                   COALESCE((SELECT MAX(GREATEST(similarity(lower(a), %(q)s),
                                                similarity(regexp_replace(lower(a), %(vowels)s, %(replacement)s, 'g'), %(q)s)))
                             FROM unnest(p.aliases) a), 0)
               ) AS score
        FROM products p
        WHERE p.shop_id = %(shop)s
        ORDER BY score DESC
        LIMIT 5
        """,
        {"q": q, "shop": shop, "vowels": r"([aeiou])\1+", "replacement": r"\1"},
    )
    candidates = [dict(r) for r in await rows.fetchall()]
    return decide(candidates, context_ids)


async def resolve_customer(
    conn: AsyncConnection,
    query: str,
    context_ids: set[int] | None = None,
    shop_id: int | None = None,
) -> Resolution:
    shop = shop_id or settings.shop_id
    q = _normalise(query)

    rows = await conn.execute(
        """
        SELECT c.id, c.name, c.aliases, c.phone, c.locality,
               c.balance_paise, c.credit_limit_paise,
               GREATEST(
                   similarity(lower(c.name), %(q)s),
                   CASE WHEN split_part(lower(c.name), ' ', 1) = %(q)s THEN 1.0 ELSE 0.0 END,
                   COALESCE((SELECT MAX(similarity(lower(a), %(q)s))
                             FROM unnest(c.aliases) a), 0)
               ) AS score
        FROM customers c
        WHERE c.shop_id = %(shop)s
        ORDER BY score DESC
        LIMIT 5
        """,
        {"q": q, "shop": shop},
    )
    candidates = [dict(r) for r in await rows.fetchall()]
    return decide(candidates, context_ids)


# ── Unit / quantity helpers ──────────────────────────────────────────────────

UNIT_SYNONYMS: dict[str, str] = {
    "kilo": "kg", "kilogram": "kg", "kilograms": "kg", "kgs": "kg",
    "litre": "litre", "liter": "litre", "ltr": "litre", "litres": "litre", "liters": "litre",
    "pkt": "packet", "packs": "packet", "pack": "packet", "packets": "packet",
    "pieces": "piece", "pcs": "piece", "nos": "piece",
}

FRACTION_WORDS: dict[str, float] = {
    "aadha": 0.5, "half": 0.5, "आधा": 0.5,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5,
    "dedh": 1.5,
    "dhai": 2.5,
    "savaa": 1.25,
}


def normalise_unit(unit: str) -> str:
    return UNIT_SYNONYMS.get(unit.lower().strip(), unit.lower().strip())


def parse_qty(qty: float | int | str | None) -> float:
    """Reject unclear, nonfinite, nonpositive or over-precise quantities."""
    if qty is None or isinstance(qty, bool):
        raise ValueError("Please specify a valid quantity")
    s = str(qty).lower().strip()
    value = FRACTION_WORDS[s] if s in FRACTION_WORDS else float(s)
    if not math.isfinite(value) or value <= 0 or value > 999999999 or round(value, 3) != value:
        raise ValueError("Quantity must be positive with at most three decimal places")
    return float(value)
