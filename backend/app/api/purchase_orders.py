"""Purchase orders REST endpoints."""
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services.procurement import get_purchase_orders, get_po_items
from app.config import settings

router = APIRouter(prefix="/api/purchase-orders", tags=["purchase-orders"])


@router.get("")
async def list_purchase_orders():
    async with get_conn() as conn:
        pos = await get_purchase_orders(conn)
        for po in pos:
            po["items"] = await get_po_items(conn, po["id"])
    return pos


@router.get("/{po_id}")
async def get_po(po_id: int):
    async with get_conn() as conn:
        pos = await get_purchase_orders(conn)
        po = next((p for p in pos if p["id"] == po_id), None)
        if not po:
            raise HTTPException(404, "Purchase order not found")
        po["items"] = await get_po_items(conn, po_id)
    return po


@router.post("/{po_id}/approve")
async def approve_po(po_id: int):
    """Manual approve from dashboard."""
    async with get_conn() as conn:
        row = await (await conn.execute(
            "SELECT * FROM purchase_orders WHERE id = %s AND shop_id = %s",
            (po_id, settings.shop_id),
        )).fetchone()
        if not row:
            raise HTTPException(404, "Purchase order not found")
        if dict(row)["status"] != "draft":
            raise HTTPException(400, f"PO is already {dict(row)['status']}")
        await conn.execute(
            "UPDATE purchase_orders SET status = 'approved', approved_at = now() WHERE id = %s",
            (po_id,),
        )
    return {"status": "approved", "po_id": po_id}
