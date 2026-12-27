"""Sales service: propose and commit sales with inventory and ledger updates."""
from __future__ import annotations

import hashlib
import json
from typing import Any
from decimal import Decimal, ROUND_HALF_UP
from app.services.validation import to_paise

from psycopg import AsyncConnection

from app.config import settings
from app.services import pending as pending_svc
from app.services.resolver import resolve_product, resolve_customer, normalise_unit, parse_qty


class InsufficientStock(Exception):
    def __init__(self, product_id: int, available: float):
        self.product_id = product_id
        self.available = available


class SaleError(Exception):
    pass


def _idem_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:32]


def _format_rupees(paise: int) -> str:
    r = paise // 100
    p = paise % 100
    if p:
        return f"Rs {r}.{p:02d}"
    return f"Rs {r}"


async def propose_sale(
    conn: AsyncConnection,
    session_id: str,
    items_raw: list[dict],
    customer: str | None = None,
    credit_rupees: float | None = None,
    paid_rupees: float | None = None,
    context_product_ids: set[int] | None = None,
    context_customer_ids: set[int] | None = None,
) -> dict[str, Any]:
    """
    Resolve items and customer, validate stock, build pending action.
    Returns a result dict with status key.
    """
    resolved_items: list[dict] = []
    ambiguous_items: list[dict] = []

    for raw in items_raw:
        query = raw.get("product", "")
        try:
            qty = parse_qty(raw.get("qty"))
        except (ValueError, TypeError):
            return {"status": "invalid_quantity", "detail": "Please specify the quantity clearly"}
        unit = normalise_unit(raw.get("unit") or "")

        res = await resolve_product(conn, query, context_product_ids)
        if res.status == "not_found":
            return {"status": "not_found", "detail": f"Product not found: '{query}'"}
        if res.status == "ambiguous":
            ambiguous_items.append({
                "query": query,
                "candidates": [{"id": c["id"], "name": c["name"]} for c in res.candidates],
            })
            continue

        product = res.match
        # Unit mismatch check
        if unit and unit != product["unit"]:
            return {
                "status": "unit_mismatch",
                "detail": f"'{product['name']}' is sold by {product['unit']}, not {unit}",
                "product": product["name"],
                "expected_unit": product["unit"],
            }

        if product["unit"] in {"packet", "piece", "bottle"} and not qty.is_integer():
            return {"status": "invalid_quantity", "detail": "This item requires a whole number of units"}

        # Merge duplicate lines
        existing = next((x for x in resolved_items if x["product_id"] == product["id"]), None)
        if existing:
            existing["qty"] = round(existing["qty"] + qty, 3)
        else:
            resolved_items.append({
                "product_id": product["id"],
                "product_name": product["name"],
                "unit": product["unit"],
                "qty": qty,
                "price_paise": product["price_paise"],
                "stock_qty": float(product["stock_qty"]),
            })

    if ambiguous_items:
        return {"status": "ambiguous", "ambiguous_items": ambiguous_items}

    if not resolved_items:
        return {"status": "not_found", "detail": "No items could be resolved"}

    # Stock check
    for item in resolved_items:
        if item["qty"] > item["stock_qty"]:
            return {
                "status": "insufficient_stock",
                "product": item["product_name"],
                "requested": item["qty"],
                "available": item["stock_qty"],
                "unit": item["unit"],
            }

    # Compute totals
    for item in resolved_items:
        item["line_total_paise"] = int((Decimal(str(item["qty"])) * item["price_paise"]).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    total_paise = sum(item["line_total_paise"] for item in resolved_items)

    # Determine credit / paid split
    credit_paise = 0
    resolved_customer = None

    try:
        credit_input = to_paise(credit_rupees) if credit_rupees is not None else None
        paid_input = to_paise(paid_rupees) if paid_rupees is not None else None
    except ValueError as exc:
        return {"status": "error", "detail": str(exc)}
    if credit_input is not None:
        credit_paise = credit_input
    elif paid_input is not None:
        credit_paise = total_paise - paid_input
    if not 0 <= credit_paise <= total_paise or (paid_input is not None and paid_input + credit_paise != total_paise):
        return {"status": "error", "detail": "Cash and credit must add up to the exact sale total"}
    paid_paise = total_paise - credit_paise

    if credit_paise > 0:
        if not customer:
            return {"status": "error", "detail": "Customer name required for credit sale"}
        cust_res = await resolve_customer(conn, customer, context_customer_ids)
        if cust_res.status == "not_found":
            return {"status": "not_found", "detail": f"Customer not found: '{customer}'"}
        if cust_res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "detail": "Multiple customers match",
                "candidates": [{"id": c["id"], "name": c["name"]} for c in cust_res.candidates],
            }
        resolved_customer = cust_res.match
        new_balance = resolved_customer["balance_paise"] + credit_paise
        if new_balance > resolved_customer["credit_limit_paise"]:
            return {
                "status": "credit_limit_exceeded",
                "customer": resolved_customer["name"],
                "current_balance": resolved_customer["balance_paise"],
                "credit_limit": resolved_customer["credit_limit_paise"],
                "new_balance_would_be": new_balance,
                "detail": "New balance would exceed credit limit",
            }
    elif customer:
        # Customer mentioned but no credit — resolve anyway for the name in receipt
        cust_res = await resolve_customer(conn, customer, context_customer_ids)
        if cust_res.status != "resolved":
            return {
                "status": cust_res.status,
                "detail": "Please clarify the customer, or explicitly use a walk-in sale",
                "candidates": [{"id": c["id"], "name": c["name"]} for c in cust_res.candidates],
            }
        resolved_customer = cust_res.match

    # Build payload (all amounts in paise, all ids resolved)
    payload = {
        "items": [
            {
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "qty": item["qty"],
                "unit": item["unit"],
                "price_paise": item["price_paise"],
                "line_total_paise": item["line_total_paise"],
            }
            for item in resolved_items
        ],
        "customer_id": resolved_customer["id"] if resolved_customer else None,
        "customer_name": resolved_customer["name"] if resolved_customer else None,
        "total_paise": total_paise,
        "paid_paise": paid_paise,
        "credit_paise": credit_paise,
    }

    fingerprint = pending_svc.compute_fingerprint("sale", payload)
    if await pending_svc.check_duplicate(conn, fingerprint, "sale"):
        return {
            "status": "duplicate_suspected",
            "detail": "An identical sale was recorded very recently",
            "summary": _build_summary(payload),
        }

    summary = _build_summary(payload)
    pa = await pending_svc.create_pending(conn, session_id, "sale", payload, summary)

    return {
        "status": "needs_confirmation",
        "token": pa["token"],
        "summary": summary,
        "total_rupees": total_paise / 100,
        "paid_rupees": paid_paise / 100,
        "credit_rupees": credit_paise / 100,
        "items": payload["items"],
        "customer": payload["customer_name"],
        "say": summary,
    }


def _build_summary(payload: dict) -> str:
    cust = payload.get("customer_name") or "Walk-in"
    items_str = ", ".join(
        f"{it['product_name']} {it['qty']} {it['unit']}"
        for it in payload["items"]
    )
    total = _format_rupees(payload["total_paise"])
    credit = _format_rupees(payload["credit_paise"])
    paid = _format_rupees(payload["paid_paise"])
    if payload["credit_paise"] > 0:
        return (
            f"{cust}: {items_str}, total {total}, "
            f"{credit} udhaar, {paid} cash"
        )
    return f"{cust}: {items_str}, total {total}, cash"


async def commit_sale(conn: AsyncConnection, pa: dict, session_id: str) -> dict[str, Any]:
    """
    Execute the sale transaction atomically.
    Returns receipt dict or raises on error.
    """
    p = pa["payload"]
    if isinstance(p, str):
        p = json.loads(p)

    idem_key = _idem_key(pa["token"])

    async with conn.transaction():
        # Insert sale (idempotent)
        row = await (await conn.execute(
            """
            INSERT INTO sales
              (shop_id, customer_id, total_paise, paid_paise, credit_paise, idempotency_key, session_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id
            """,
            (
                settings.shop_id,
                p["customer_id"],
                p["total_paise"],
                p["paid_paise"],
                p["credit_paise"],
                idem_key,
                session_id,
            ),
        )).fetchone()

        if row is None:
            # Idempotent replay — return existing sale
            existing = await (await conn.execute(
                "SELECT * FROM sales WHERE idempotency_key = %s", (idem_key,)
            )).fetchone()
            return {"status": "committed", "sale_id": existing["id"], "idempotent_replay": True}

        sale_id = row["id"]

        for item in sorted(p["items"], key=lambda item: item["product_id"]):
            # Decrement stock atomically — fail if not enough
            stock_row = await (await conn.execute(
                """
                UPDATE products
                SET stock_qty = stock_qty - %s
                WHERE id = %s AND stock_qty >= %s AND shop_id = %s AND price_paise = %s
                RETURNING stock_qty
                """,
                (item["qty"], item["product_id"], item["qty"], settings.shop_id, item["price_paise"]),
            )).fetchone()

            if stock_row is None:
                raise InsufficientStock(item["product_id"], 0)

            await conn.execute(
                """
                INSERT INTO sale_items
                  (sale_id, product_id, qty, unit_price_paise, line_total_paise)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (sale_id, item["product_id"], item["qty"],
                 item["price_paise"], item["line_total_paise"]),
            )
            await conn.execute(
                """
                INSERT INTO inventory_movements
                  (product_id, delta, reason, ref_type, ref_id)
                VALUES (%s, %s, 'sale', 'sale', %s)
                """,
                (item["product_id"], -item["qty"], sale_id),
            )

        # Ledger credit if applicable
        new_balance = None
        if p["credit_paise"] > 0 and p["customer_id"]:
            bal_row = await (await conn.execute(
                """
                UPDATE customers
                SET balance_paise = balance_paise + %s
                WHERE id = %s AND shop_id = %s
                  AND balance_paise + %s <= credit_limit_paise
                RETURNING balance_paise
                """,
                (p["credit_paise"], p["customer_id"], settings.shop_id, p["credit_paise"]),
            )).fetchone()
            if bal_row is None:
                raise SaleError("Customer unavailable or current credit limit exceeded")
            new_balance = bal_row["balance_paise"]

            await conn.execute(
                """
                INSERT INTO ledger_entries
                  (shop_id, customer_id, kind, amount_paise, balance_after_paise, sale_id, idempotency_key)
                VALUES (%s, %s, 'credit', %s, %s, %s, %s)
                """,
                (
                    settings.shop_id,
                    p["customer_id"],
                    p["credit_paise"],
                    new_balance,
                    sale_id,
                    idem_key + ":L",
                ),
            )

        await pending_svc.mark_committed(conn, pa["token"])

    return {
        "status": "committed",
        "sale_id": sale_id,
        "total_rupees": p["total_paise"] / 100,
        "paid_rupees": p["paid_paise"] / 100,
        "credit_rupees": p["credit_paise"] / 100,
        "customer": p.get("customer_name"),
        "new_balance_rupees": new_balance / 100 if new_balance is not None else None,
        "items": p["items"],
    }
