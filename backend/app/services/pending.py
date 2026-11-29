"""Pending actions lifecycle: create, commit, cancel, expire, fingerprint."""
from __future__ import annotations

import hashlib
import json
import random
import string
from datetime import datetime, timedelta, timezone

from psycopg import AsyncConnection

from app.config import settings


def _new_token() -> str:
    chars = string.ascii_letters + string.digits
    return "pa_" + "".join(random.choices(chars, k=8))


def compute_fingerprint(action_type: str, payload: dict) -> str:
    """Stable hash of action type + normalised payload for duplicate detection."""
    stable = json.dumps(
        {"t": action_type, "p": payload},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(stable.encode()).hexdigest()[:32]


async def create_pending(
    conn: AsyncConnection,
    session_id: str,
    action_type: str,
    payload: dict,
    summary: str,
) -> dict:
    """
    Cancel any existing open pending action for this session, then create a new one.
    Returns the new pending action dict.
    """
    # Cancel previous open action for this session
    await conn.execute(
        """
        UPDATE pending_actions SET status = 'cancelled'
        WHERE session_id = %s AND status = 'pending'
        """,
        (session_id,),
    )

    token = _new_token()
    fingerprint = compute_fingerprint(action_type, payload)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.pending_ttl_seconds)

    await conn.execute(
        """
        INSERT INTO pending_actions (token, session_id, action_type, payload, summary,
                                     fingerprint, status, proposed_at, expires_at)
        VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s, %s)
        """,
        (token, session_id, action_type, json.dumps(payload), summary,
         fingerprint, now, expires_at),
    )
    return {
        "token": token,
        "action_type": action_type,
        "summary": summary,
        "expires_at": expires_at.isoformat(),
    }


async def get_pending(conn: AsyncConnection, token: str) -> dict | None:
    row = await (await conn.execute(
        "SELECT * FROM pending_actions WHERE token = %s", (token,)
    )).fetchone()
    return dict(row) if row else None


async def check_duplicate(
    conn: AsyncConnection,
    fingerprint: str,
    action_type: str,
) -> bool:
    """Return True if a committed action with the same fingerprint exists within the window."""
    row = await (await conn.execute(
        """
        SELECT 1 FROM pending_actions
        WHERE fingerprint = %s
          AND action_type = %s
          AND status = 'committed'
          AND proposed_at > now() - interval '1 second' * %s
        LIMIT 1
        """,
        (fingerprint, action_type, settings.dup_window_seconds),
    )).fetchone()
    return row is not None


async def mark_committed(conn: AsyncConnection, token: str) -> None:
    await conn.execute(
        "UPDATE pending_actions SET status = 'committed' WHERE token = %s", (token,)
    )


async def mark_failed(conn: AsyncConnection, token: str, reason: str = "") -> None:
    await conn.execute(
        "UPDATE pending_actions SET status = 'failed' WHERE token = %s", (token,)
    )


async def cancel_pending(conn: AsyncConnection, token: str) -> None:
    await conn.execute(
        "UPDATE pending_actions SET status = 'cancelled' WHERE token = %s", (token,)
    )


async def expire_stale(conn: AsyncConnection) -> int:
    """Mark expired pending actions. Returns count."""
    result = await conn.execute(
        """
        UPDATE pending_actions SET status = 'expired'
        WHERE status = 'pending' AND expires_at < now()
        RETURNING token
        """
    )
    rows = await result.fetchall()
    return len(rows)
