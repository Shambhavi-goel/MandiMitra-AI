"""Sales REST endpoints."""
from datetime import date
from typing import Optional
from fastapi import APIRouter, Query
from app.db import get_conn
from app.config import settings

router = APIRouter(prefix="/api/sales", tags=["sales"])


@router.get("")
async def list_sales(
    sale_date: Optional[str] = Query(default=None, alias="date"),
    limit: int = Query(default=50, le=200),
):
    async with get_conn() as conn:
        if sale_date:
            d = date.fromisoformat(sale_date)
            rows = await (await conn.execute(
                """
                SELECT s.*, c.name AS customer_name
                FROM sales s
                LEFT JOIN customers c ON c.id = s.customer_id
                WHERE s.shop_id = %s AND (s.created_at AT TIME ZONE 'Asia/Kolkata')::date = %s
                ORDER BY s.created_at DESC
                LIMIT %s
                """,
                (settings.shop_id, d, limit),
            )).fetchall()
        else:
            rows = await (await conn.execute(
                """
                SELECT s.*, c.name AS customer_name
                FROM sales s
                LEFT JOIN customers c ON c.id = s.customer_id
                WHERE s.shop_id = %s
                ORDER BY s.created_at DESC
                LIMIT %s
                """,
                (settings.shop_id, limit),
            )).fetchall()

        sales = []
        for row in rows:
            sale = dict(row)
            items = await (await conn.execute(
                """
                SELECT si.*, p.name AS product_name, p.unit
                FROM sale_items si
                JOIN products p ON p.id = si.product_id
                WHERE si.sale_id = %s
                """,
                (sale["id"],),
            )).fetchall()
            sale["items"] = [dict(i) for i in items]
            sales.append(sale)
    return sales
