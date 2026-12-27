"""Procurement service: reorder suggestions and purchase order management."""
from __future__ import annotations

import json
import math
from typing import Any

from psycopg import AsyncConnection

from app.config import settings
from app.services import pending as pending_svc
from app.services.inventory import get_stock_info
from app.services.resolver import parse_qty


async def suggest_reorder(
    conn: AsyncConnection,
    product_id: int,
    session_id: str,
) -> dict[str, Any]:
    """
    Compute reorder quantity, create a draft PO, and return a suggestion.
    Pure read + draft creation (no confirm needed to create draft).
    """
    stock = await get_stock_info(conn, product_id)
    if not stock:
        return {"status": "not_found"}

    if not stock["low_stock"]:
        return {
            "status": "not_low",
            "product": stock["name"],
            "stock_qty": float(stock["stock_qty"]),
            "unit": stock["unit"],
            "threshold": float(stock["reorder_threshold"]),
        }

    supplier_id = stock["supplier_id"]
    if not supplier_id:
        return {
            "status": "no_supplier",
            "product": stock["name"],
            "detail": "No supplier configured for this product",
        }

    supplier = await (await conn.execute(
        "SELECT * FROM suppliers WHERE id = %s", (supplier_id,)
    )).fetchone()
    if not supplier:
        return {"status": "no_supplier", "product": stock["name"]}
    supplier = dict(supplier)

    # Reorder formula
    sold_7d = float(stock["sold_7d"] or 0)
    daily_velocity = sold_7d / 7 if sold_7d > 0 else 0.1
    cover_days = supplier["lead_time_days"] + 3  # 3-day safety buffer
    threshold = float(stock["reorder_threshold"])
    current = float(stock["stock_qty"])
    lot_size = float(stock["reorder_qty"]) or 1.0

    target_stock = daily_velocity * cover_days + threshold
    raw_qty = max(0, target_stock - current)
    if lot_size > 0:
        suggested_qty = math.ceil(raw_qty / lot_size) * lot_size
    else:
        suggested_qty = math.ceil(raw_qty)

    if suggested_qty <= 0:
        suggested_qty = lot_size

    cost_paise = int(suggested_qty * stock["cost_paise"])
    min_order = supplier["min_order_value_paise"]

    note = None
    if cost_paise < min_order:
        note = (
            f"Below supplier minimum order of Rs {min_order // 100}. "
            "Consider adding other low-stock items."
        )

    # Create draft PO
    po_row = await (await conn.execute(
        """
        INSERT INTO purchase_orders (shop_id, supplier_id, status, total_paise)
        VALUES (%s, %s, 'draft', %s)
        RETURNING id
        """,
        (settings.shop_id, supplier_id, cost_paise),
    )).fetchone()
    po_id = po_row["id"]

    await conn.execute(
        """
        INSERT INTO purchase_order_items (po_id, product_id, qty, unit_cost_paise)
        VALUES (%s, %s, %s, %s)
        """,
        (po_id, product_id, suggested_qty, stock["cost_paise"]),
    )

    reasoning = {
        "daily_velocity": round(daily_velocity, 2),
        "cover_days": cover_days,
        "target_stock": round(target_stock, 2),
        "current_stock": current,
        "lot_size": lot_size,
    }

    return {
        "status": "suggestion_ready",
        "product": stock["name"],
        "unit": stock["unit"],
        "current_stock": current,
        "threshold": threshold,
        "suggested_qty": suggested_qty,
        "supplier": supplier["name"],
        "lead_time_days": supplier["lead_time_days"],
        "est_cost_rupees": cost_paise / 100,
        "draft_po_id": po_id,
        "reasoning": reasoning,
        "note": note,
        "say": (
            f"{stock['name']} sirf {current} {stock['unit']} bacha hai. "
            f"7 din mein {sold_7d:.1f} {stock['unit']} bika. "
            f"{supplier['name']} se {suggested_qty} {stock['unit']} mangwa lein, "
            f"lagbhag Rs {cost_paise // 100}?"
        ),
    }


async def propose_purchase_order(
    conn: AsyncConnection,
    session_id: str,
    draft_po_id: int,
    qty: float | None = None,
) -> dict[str, Any]:
    """Propose approving a draft PO (optionally with updated qty)."""
    po = await (await conn.execute(
        "SELECT * FROM purchase_orders WHERE id = %s AND shop_id = %s",
        (draft_po_id, settings.shop_id),
    )).fetchone()

    if not po:
        return {"status": "not_found", "detail": "Purchase order not found"}
    po = dict(po)

    if po["status"] != "draft":
        return {"status": "error", "detail": f"PO is already {po['status']}"}

    items = await (await conn.execute(
        """
        SELECT poi.*, p.name AS product_name, p.unit
        FROM purchase_order_items poi
        JOIN products p ON p.id = poi.product_id
        WHERE poi.po_id = %s
        """,
        (draft_po_id,),
    )).fetchall()
    items = [dict(i) for i in items]

    supplier = await (await conn.execute(
        "SELECT name, min_order_value_paise FROM suppliers WHERE id = %s AND shop_id = %s", (po["supplier_id"], settings.shop_id)
    )).fetchone()
    supplier_name = supplier["name"] if supplier else "Unknown"

    # Apply qty override if provided
    if qty is not None:
        if len(items) != 1:
            return {"status": "error", "detail": "Quantity override requires a single-item draft"}
        try:
            qty = parse_qty(qty)
        except (TypeError, ValueError):
            return {"status": "invalid_quantity", "detail": "Please specify a positive quantity"}
        if items[0]["unit"] in {"packet", "piece", "bottle"} and not qty.is_integer():
            return {"status": "invalid_quantity", "detail": "Specify whole units"}
        items[0]["qty"] = qty
        items[0]["line_total_paise"] = round(qty * items[0]["unit_cost_paise"])
        total_paise = items[0]["line_total_paise"]
    else:
        total_paise = sum(
            round(float(i["qty"]) * i["unit_cost_paise"]) for i in items
        )

    if not supplier or total_paise < supplier["min_order_value_paise"]:
        return {"status": "below_supplier_minimum", "detail": "Order total is below the supplier minimum; adjust the draft quantity"}
    items_str = ", ".join(
        f"{i['product_name']} {i['qty']} {i['unit']}" for i in items
    )
    summary = (
        f"Purchase order: {supplier_name}, {items_str}, total Rs {total_paise / 100:.2f}"
    )

    payload = {
        "po_id": draft_po_id,
        "supplier_name": supplier_name,
        "items": [
            {
                "product_id": i["product_id"],
                "product_name": i["product_name"],
                "qty": float(i["qty"]),
                "unit": i["unit"],
                "unit_cost_paise": i["unit_cost_paise"],
            }
            for i in items
        ],
        "total_paise": total_paise,
    }

    pa = await pending_svc.create_pending(conn, session_id, "po", payload, summary)

    return {
        "status": "needs_confirmation",
        "token": pa["token"],
        "summary": summary,
        "supplier": supplier_name,
        "items": payload["items"],
        "total_rupees": total_paise / 100,
        "say": f"{summary}. Approve karun?",
    }


async def commit_purchase_order(
    conn: AsyncConnection,
    pa: dict,
    session_id: str,
) -> dict[str, Any]:
    p = pa["payload"]
    if isinstance(p, str):
        p = json.loads(p)

    async with conn.transaction():
        row = await (await conn.execute(
            """
            UPDATE purchase_orders
            SET status = 'approved', approved_at = now(), total_paise = %s
            WHERE id = %s AND shop_id = %s AND status = 'draft'
            RETURNING id
            """,
            (p["total_paise"], p["po_id"], settings.shop_id),
        )).fetchone()
        if not row:
            raise ValueError("Purchase order is no longer a draft")
        for item in p["items"]:
            updated = await conn.execute(
                "UPDATE purchase_order_items SET qty = %s WHERE po_id = %s AND product_id = %s AND unit_cost_paise = %s",
                (item["qty"], p["po_id"], item["product_id"], item["unit_cost_paise"]),
            )
            if updated.rowcount != 1:
                raise ValueError("Purchase order items changed; propose again")
        await pending_svc.mark_committed(conn, pa["token"])

    return {
        "status": "committed",
        "po_id": p["po_id"],
        "supplier": p["supplier_name"],
        "total_rupees": p["total_paise"] / 100,
        "items": p["items"],
        "say": (
            f"Ho gaya. {p['supplier_name']} ka purchase order approve ho gaya (supplier ko bheja nahi gaya), "
            f"total Rs {p['total_paise'] // 100}."
        ),
    }


async def get_purchase_orders(conn: AsyncConnection) -> list[dict]:
    pos = await (await conn.execute(
        """
        SELECT po.*, s.name AS supplier_name
        FROM purchase_orders po
        JOIN suppliers s ON s.id = po.supplier_id
        WHERE po.shop_id = %s
        ORDER BY po.created_at DESC
        LIMIT 50
        """,
        (settings.shop_id,),
    )).fetchall()
    return [dict(p) for p in pos]


async def get_po_items(conn: AsyncConnection, po_id: int) -> list[dict]:
    rows = await (await conn.execute(
        """
        SELECT poi.*, p.name AS product_name, p.unit
        FROM purchase_order_items poi
        JOIN products p ON p.id = poi.product_id
        WHERE poi.po_id = %s
        """,
        (po_id,),
    )).fetchall()
    return [dict(r) for r in rows]
