"""Post-commit verification: re-read rows and confirm intended effect."""
from __future__ import annotations

import json
from typing import Any

from psycopg import AsyncConnection


async def verify_sale(conn: AsyncConnection, sale_id: int, payload: dict) -> dict[str, Any]:
    """
    Re-read committed sale and confirm rows match intended effect.
    Returns {verified: bool, discrepancies: list}.
    """
    if isinstance(payload, str):
        payload = json.loads(payload)

    discrepancies = []

    # Check sale row
    sale = await (await conn.execute(
        "SELECT * FROM sales WHERE id = %s", (sale_id,)
    )).fetchone()

    if not sale:
        return {"verified": False, "discrepancies": ["Sale row not found"]}

    sale = dict(sale)
    if sale["total_paise"] != payload["total_paise"]:
        discrepancies.append(
            f"total mismatch: expected {payload['total_paise']}, got {sale['total_paise']}"
        )

    # Check stock decrements
    for item in payload.get("items", []):
        prod = await (await conn.execute(
            "SELECT name, stock_qty FROM products WHERE id = %s",
            (item["product_id"],),
        )).fetchone()
        if not prod:
            discrepancies.append(f"Product {item['product_id']} not found")
            continue
        # We can't compare without the pre-commit snapshot, but we verify stock >= 0
        if float(prod["stock_qty"]) < 0:
            discrepancies.append(f"Negative stock for {prod['name']}")

    # Check ledger entry if credit
    if payload.get("credit_paise", 0) > 0:
        le = await (await conn.execute(
            "SELECT * FROM ledger_entries WHERE sale_id = %s", (sale_id,)
        )).fetchone()
        if not le:
            discrepancies.append("Ledger credit entry missing")
        elif dict(le)["amount_paise"] != payload["credit_paise"]:
            discrepancies.append("Ledger credit amount mismatch")

    return {"verified": len(discrepancies) == 0, "discrepancies": discrepancies}


async def verify_repayment(
    conn: AsyncConnection,
    customer_id: int,
    amount_paise: int,
    expected_balance_after: int,
) -> dict[str, Any]:
    discrepancies = []

    cust = await (await conn.execute(
        "SELECT balance_paise FROM customers WHERE id = %s", (customer_id,)
    )).fetchone()

    if not cust:
        return {"verified": False, "discrepancies": ["Customer not found"]}

    if dict(cust)["balance_paise"] != expected_balance_after:
        discrepancies.append(
            f"Balance mismatch: expected {expected_balance_after}, "
            f"got {dict(cust)['balance_paise']}"
        )

    return {"verified": len(discrepancies) == 0, "discrepancies": discrepancies}
