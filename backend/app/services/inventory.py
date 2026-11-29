"""Inventory reads and movements."""
from __future__ import annotations

from psycopg import AsyncConnection

from app.config import settings


async def get_product(conn: AsyncConnection, product_id: int) -> dict | None:
    row = await (await conn.execute(
        "SELECT * FROM products WHERE id = %s AND shop_id = %s",
        (product_id, settings.shop_id),
    )).fetchone()
    return dict(row) if row else None


async def get_all_products(conn: AsyncConnection) -> list[dict]:
    rows = await (await conn.execute(
        """
        SELECT p.*, s.name AS supplier_name,
               (p.stock_qty <= p.reorder_threshold) AS low_stock,
               COALESCE((
                   SELECT SUM(ABS(im.delta))
                   FROM inventory_movements im
                   WHERE im.product_id = p.id
                     AND im.reason = 'sale'
                     AND im.created_at > now() - interval '7 days'
               ), 0) AS sold_7d
        FROM products p
        LEFT JOIN suppliers s ON s.id = p.supplier_id
        WHERE p.shop_id = %s
        ORDER BY p.name
        """,
        (settings.shop_id,),
    )).fetchall()
    return [dict(r) for r in rows]


async def get_stock_info(conn: AsyncConnection, product_id: int) -> dict | None:
    row = await (await conn.execute(
        """
        SELECT p.*,
               (p.stock_qty <= p.reorder_threshold) AS low_stock,
               COALESCE((
                   SELECT SUM(ABS(im.delta))
                   FROM inventory_movements im
                   WHERE im.product_id = p.id
                     AND im.reason = 'sale'
                     AND im.created_at > now() - interval '7 days'
               ), 0) AS sold_7d,
               COALESCE((
                   SELECT SUM(ABS(im.delta))
                   FROM inventory_movements im
                   WHERE im.product_id = p.id
                     AND im.reason = 'sale'
                     AND im.created_at > now() - interval '14 days'
               ), 0) AS sold_14d
        FROM products p
        WHERE p.id = %s AND p.shop_id = %s
        """,
        (product_id, settings.shop_id),
    )).fetchone()
    return dict(row) if row else None


async def record_movement(
    conn: AsyncConnection,
    product_id: int,
    delta: float,
    reason: str,
    ref_type: str | None = None,
    ref_id: int | None = None,
) -> None:
    await conn.execute(
        """
        INSERT INTO inventory_movements (product_id, delta, reason, ref_type, ref_id)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (product_id, delta, reason, ref_type, ref_id),
    )
