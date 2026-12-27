"""Explicit dashboard approval/cancellation for the local demo."""
from fastapi import APIRouter, HTTPException

from app.db import get_conn
from app.services import pending as pending_svc
from app.voice.confirm_gate import SessionState
from app.voice.gateway import dispatch_tool
from app.voice.hindi_reply import receipt_hi

router = APIRouter(prefix="/api/pending", tags=["pending"])


@router.get("")
async def list_pending():
    async with get_conn() as conn:
        await pending_svc.expire_stale(conn)
        rows = await (await conn.execute(
            "SELECT token, session_id, action_type, summary, expires_at "
            "FROM pending_actions WHERE status = 'pending' ORDER BY proposed_at DESC"
        )).fetchall()
    return [dict(r) for r in rows]


async def _dashboard_action(token: str, tool: str):
    async with get_conn() as conn:
        pa = await pending_svc.get_pending(conn, token)
    if not pa:
        raise HTTPException(404, "Pending action not found")
    # Explicit click, not a fabricated spoken affirmation.
    session = SessionState(id=pa["session_id"])
    result = await dispatch_tool(session, tool, {"token": token}, dashboard_approval=True)
    if result.get("status") not in {"committed", "cancelled"}:
        raise HTTPException(409, detail=result.get("reason", result.get("status")))
    return {**result, "reply_hi": receipt_hi(result)}


@router.post("/{token}/confirm")
async def manual_confirm(token: str):
    return await _dashboard_action(token, "confirm_action")


@router.post("/{token}/cancel")
async def manual_cancel(token: str):
    return await _dashboard_action(token, "cancel_action")
