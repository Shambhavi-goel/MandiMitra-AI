"""Pending actions REST endpoints (manual approve/reject from dashboard)."""
from fastapi import APIRouter, HTTPException
from app.db import get_conn
from app.services import pending as pending_svc
from app.config import settings

router = APIRouter(prefix="/api/pending", tags=["pending"])


@router.get("")
async def list_pending():
    async with get_conn() as conn:
        rows = await (await conn.execute(
            """
            SELECT * FROM pending_actions
            WHERE status = 'pending'
            ORDER BY proposed_at DESC
            """,
        )).fetchall()
    return [dict(r) for r in rows]


@router.post("/{token}/confirm")
async def manual_confirm(token: str):
    """Dashboard manual approval (bypasses voice gate for demo fallback)."""
    async with get_conn() as conn:
        pa = await pending_svc.get_pending(conn, token)
        if not pa:
            raise HTTPException(404, "Pending action not found")
        if pa["status"] != "pending":
            raise HTTPException(400, f"Action is already {pa['status']}")

        # Import here to avoid circular imports
        from app.voice.confirm_gate import SessionState
        from app.voice.gateway import dispatch_tool

        # Create a temporary session with affirmative context
        fake_session = SessionState(id=pa["session_id"])
        fake_session.on_user_text("haan kar do")
        from app.voice.confirm_gate import PendingState
        import json
        fake_session.pending[token] = PendingState(
            token=token,
            action_type=pa["action_type"],
            summary=pa["summary"],
            proposed_at=pa["proposed_at"],
            expires_at=pa["expires_at"],
        )
        # Mark read-back as done so gate sees affirmative turn after it
        from datetime import datetime, timezone, timedelta
        fake_session.pending[token].read_back_done_ts = (
            datetime.now(timezone.utc) - timedelta(seconds=5)
        )

        result = await dispatch_tool(fake_session, "confirm_action", {"token": token})
    return result


@router.post("/{token}/cancel")
async def manual_cancel(token: str):
    async with get_conn() as conn:
        pa = await pending_svc.get_pending(conn, token)
        if not pa:
            raise HTTPException(404, "Pending action not found")
        await pending_svc.cancel_pending(conn, token)
    from app.voice.events import broadcast
    await broadcast("cancelled", {"token": token})
    return {"status": "cancelled"}
