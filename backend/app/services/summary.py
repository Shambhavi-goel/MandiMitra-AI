"""Daily summary aggregates."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg import AsyncConnection

from app.config import settings


async def get_daily_summary(
    conn: AsyncConnection,
    for_date: date | None = None,
) -> dict:
    if for_date is None:
        for_date = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    day_start = datetime(for_date.year, for_date.month, for_date.day, 0, 0, 0,
                         tzinfo=ZoneInfo("Asia/Kolkata"))
    day_end = day_start + timedelta(days=1)

    # Total sales stats
    sales_row = await (await conn.execute(
        """
        SELECT
            COUNT(*) AS num_bills,
            COALESCE(SUM(total_paise), 0) AS total_paise,
            COALESCE(SUM(paid_paise), 0)  AS cash_paise,
            COALESCE(SUM(credit_paise), 0) AS credit_paise
        FROM sales
        WHERE shop_id = %s AND created_at >= %s AND created_at < %s
        """,
        (settings.shop_id, day_start, day_end),
    )).fetchone()
    sales = dict(sales_row)

    # Top 3 items
    top_items = await (await conn.execute(
        """
        SELECT p.name, p.unit,
               SUM(si.qty) AS total_qty,
               SUM(si.line_total_paise) AS total_paise
        FROM sale_items si
        JOIN sales s ON s.id = si.sale_id
        JOIN products p ON p.id = si.product_id
        WHERE s.shop_id = %s AND s.created_at >= %s AND created_at < %s
        GROUP BY p.id, p.name, p.unit
        ORDER BY total_paise DESC
        LIMIT 3
        """,
        (settings.shop_id, day_start, day_end),
    )).fetchall()
    top_items = [dict(r) for r in top_items]

    # Repayments received
    repayment_row = await (await conn.execute(
        """
        SELECT COALESCE(SUM(amount_paise), 0) AS repayments_paise,
               COUNT(*) AS num_repayments
        FROM ledger_entries
        WHERE shop_id = %s AND kind = 'repayment'
          AND created_at >= %s AND created_at < %s
        """,
        (settings.shop_id, day_start, day_end),
    )).fetchone()
    repayments = dict(repayment_row)

    # New udhaar given (credit sales)
    udhaar_row = await (await conn.execute(
        """
        SELECT COALESCE(SUM(credit_paise), 0) AS new_udhaar_paise
        FROM sales
        WHERE shop_id = %s AND credit_paise > 0
          AND created_at >= %s AND created_at < %s
        """,
        (settings.shop_id, day_start, day_end),
    )).fetchone()
    new_udhaar_paise = dict(udhaar_row)["new_udhaar_paise"]

    # Low stock list
    low_stock = await (await conn.execute(
        """
        SELECT name, stock_qty, unit, reorder_threshold
        FROM products
        WHERE shop_id = %s AND stock_qty <= reorder_threshold
        ORDER BY (stock_qty / NULLIF(reorder_threshold, 0)) ASC
        """,
        (settings.shop_id,),
    )).fetchall()
    low_stock = [dict(r) for r in low_stock]

    total_rupees = float(sales["total_paise"]) / 100
    cash_rupees = float(sales["cash_paise"]) / 100
    credit_rupees = float(sales["credit_paise"]) / 100

    say = (
        f"Aaj {for_date.strftime('%d %B')} ko: "
        f"{sales['num_bills']} bills, total Rs {total_rupees:.0f}, "
        f"cash Rs {cash_rupees:.0f}, udhaar Rs {credit_rupees:.0f}. "
    )
    if repayments["repayments_paise"] > 0:
        say += f"Repayments Rs {repayments['repayments_paise'] / 100:.0f}. "
    if low_stock:
        low_names = ", ".join(item["name"] for item in low_stock[:3])
        say += f"Low stock: {low_names}."

    return {
        "date": for_date.isoformat(),
        "num_bills": sales["num_bills"],
        "total_rupees": total_rupees,
        "cash_rupees": cash_rupees,
        "credit_rupees": credit_rupees,
        "new_udhaar_rupees": float(new_udhaar_paise) / 100,
        "repayments_rupees": float(repayments["repayments_paise"]) / 100,
        "num_repayments": repayments["num_repayments"],
        "top_items": [
            {
                "name": i["name"],
                "unit": i["unit"],
                "total_qty": float(i["total_qty"]),
                "total_rupees": float(i["total_paise"]) / 100,
            }
            for i in top_items
        ],
        "low_stock": [
            {
                "name": i["name"],
                "stock_qty": float(i["stock_qty"]),
                "unit": i["unit"],
                "threshold": float(i["reorder_threshold"]),
            }
            for i in low_stock
        ],
        "say": say,
    }


async def get_top_debtors(conn: AsyncConnection, limit: int = 5) -> list[dict]:
    rows = await (await conn.execute(
        """
        SELECT name, balance_paise, credit_limit_paise
        FROM customers
        WHERE shop_id = %s AND balance_paise > 0
        ORDER BY balance_paise DESC
        LIMIT %s
        """,
        (settings.shop_id, limit),
    )).fetchall()
    return [
        {
            "name": r["name"],
            "balance_rupees": r["balance_paise"] / 100,
            "credit_limit_rupees": r["credit_limit_paise"] / 100,
        }
        for r in rows
    ]
