"""Re-read transaction rows within the same transaction before reporting success."""
from decimal import Decimal

from psycopg import AsyncConnection


def _qty(value):
    return Decimal(str(value))


def _result(discrepancies):
    return {"verified": not discrepancies, "discrepancies": discrepancies}


async def verify_sale(conn: AsyncConnection, sale_id: int, payload: dict) -> dict:
    errors = []
    sale = await (await conn.execute("SELECT * FROM sales WHERE id = %s", (sale_id,))).fetchone()
    if not sale:
        return _result(["Sale row not found"])
    for field in ("total_paise", "paid_paise", "credit_paise", "customer_id"):
        if sale[field] != payload[field]:
            errors.append(f"Sale {field} mismatch")

    items = await (await conn.execute(
        "SELECT * FROM sale_items WHERE sale_id = %s", (sale_id,),
    )).fetchall()
    actual = {r["product_id"]: (_qty(r["qty"]), r["unit_price_paise"], r["line_total_paise"]) for r in items}
    expected = {r["product_id"]: (_qty(r["qty"]), r["price_paise"], r["line_total_paise"]) for r in payload["items"]}
    if actual != expected or len(items) != len(expected):
        errors.append("Sale item mismatch")

    movements = await (await conn.execute(
        "SELECT product_id, delta FROM inventory_movements WHERE ref_type = 'sale' AND ref_id = %s",
        (sale_id,),
    )).fetchall()
    if len(movements) != len(expected) or {r["product_id"]: _qty(r["delta"]) for r in movements} != {
        k: -v[0] for k, v in expected.items()
    }:
        errors.append("Inventory movement mismatch")

    ledger = await (await conn.execute(
        "SELECT le.*, c.balance_paise FROM ledger_entries le JOIN customers c ON c.id = le.customer_id WHERE sale_id = %s",
        (sale_id,),
    )).fetchall()
    if payload["credit_paise"]:
        if len(ledger) != 1 or any(
            ledger[0][k] != v for k, v in {
                "customer_id": payload["customer_id"], "kind": "credit",
                "amount_paise": payload["credit_paise"], "balance_after_paise": ledger[0]["balance_paise"],
            }.items()
        ):
            errors.append("Credit ledger mismatch")
    elif ledger:
        errors.append("Unexpected credit ledger entry")
    return _result(errors)


async def verify_repayment(conn: AsyncConnection, customer_id: int, amount_paise: int,
                           expected_balance_after: int, ledger_id: int) -> dict:
    row = await (await conn.execute(
        """SELECT le.customer_id, le.amount_paise, le.kind, le.balance_after_paise, c.balance_paise
           FROM ledger_entries le JOIN customers c ON c.id = le.customer_id WHERE le.id = %s""",
        (ledger_id,),
    )).fetchone()
    expected = {"customer_id": customer_id, "amount_paise": amount_paise, "kind": "repayment",
                "balance_after_paise": expected_balance_after, "balance_paise": expected_balance_after}
    return _result([] if row and all(row[k] == v for k, v in expected.items()) else ["Repayment ledger mismatch"])


async def verify_purchase_order(conn: AsyncConnection, payload: dict) -> dict:
    po = await (await conn.execute(
        "SELECT status, total_paise FROM purchase_orders WHERE id = %s", (payload["po_id"],),
    )).fetchone()
    items = await (await conn.execute(
        "SELECT product_id, qty, unit_cost_paise FROM purchase_order_items WHERE po_id = %s",
        (payload["po_id"],),
    )).fetchall()
    expected = {r["product_id"]: (_qty(r["qty"]), r["unit_cost_paise"]) for r in payload["items"]}
    actual = {r["product_id"]: (_qty(r["qty"]), r["unit_cost_paise"]) for r in items}
    errors = []
    if not po or po["status"] != "approved" or po["total_paise"] != payload["total_paise"]:
        errors.append("Purchase order status or total mismatch")
    if actual != expected or len(items) != len(expected):
        errors.append("Purchase order items mismatch")
    return _result(errors)
