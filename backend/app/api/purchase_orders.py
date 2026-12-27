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
    """Explicit dashboard approval; use the same proposal, commit and verification path."""
    from app.voice.confirm_gate import SessionState
    from app.voice.gateway import dispatch_tool
    from uuid import uuid4

    session = SessionState(id="dashboard_" + uuid4().hex)
    proposal = await dispatch_tool(session, "propose_purchase_order", {"draft_po_id": po_id})
    if proposal.get("status") != "needs_confirmation":
        raise HTTPException(409, proposal.get("detail", proposal["status"]))
    receipt = await dispatch_tool(session, "confirm_action", {"token": proposal["token"]},
                                  dashboard_approval=True)
    if receipt.get("status") != "committed":
        raise HTTPException(409, receipt.get("reason", receipt["status"]))
    return receipt
