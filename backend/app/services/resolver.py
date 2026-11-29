"""Entity resolution for products and customers using pg_trgm fuzzy matching."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from psycopg import AsyncConnection

from app.config import settings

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
    t = re.sub(r"[^\w\s]", " ", t)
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
        for c in candidates:
            if c["id"] in context_ids:
                c = dict(c)
                c["score"] = min(1.0, c["score"] + CONTEXT_BOOST)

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
) -> Resolution:
    shop = shop_id or settings.shop_id
    q = _normalise(query)

    rows = await conn.execute(
        """
        SELECT p.id, p.name, p.unit, p.price_paise, p.stock_qty,
               p.reorder_threshold, p.supplier_id, p.cost_paise,
               GREATEST(
                   similarity(lower(p.name), %(q)s),
                   COALESCE((SELECT MAX(similarity(lower(a), %(q)s))
                             FROM unnest(p.aliases) a), 0)
               ) AS score
        FROM products p
        WHERE p.shop_id = %(shop)s
        ORDER BY score DESC
        LIMIT 5
        """,
        {"q": q, "shop": shop},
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
    "aadha": 0.5, "half": 0.5,
    "dedh": 1.5,
    "dhai": 2.5,
    "savaa": 1.25,
}


def normalise_unit(unit: str) -> str:
    return UNIT_SYNONYMS.get(unit.lower().strip(), unit.lower().strip())


def parse_qty(qty: float | int | str | None) -> float:
    if qty is None:
        return 1.0
    if isinstance(qty, (int, float)):
        return float(qty)
    s = str(qty).lower().strip()
    if s in FRACTION_WORDS:
        return FRACTION_WORDS[s]
    try:
        return float(s)
    except ValueError:
        return 1.0
