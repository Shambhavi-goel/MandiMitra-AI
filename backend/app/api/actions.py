"""Action log and metrics REST endpoints."""
from fastapi import APIRouter, Query
from app.db import get_conn
from app.config import settings

router = APIRouter(prefix="/api", tags=["actions"])


@router.get("/actions")
async def list_actions(limit: int = Query(default=100, le=500)):
    async with get_conn() as conn:
        rows = await (await conn.execute(
            """
            SELECT * FROM action_log
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        )).fetchall()
    return [dict(r) for r in rows]


@router.get("/metrics")
async def get_metrics():
    async with get_conn() as conn:
        # Latency stats
        latency = await (await conn.execute(
            """
            SELECT
                PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms) AS median_ms,
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_ms,
                AVG(latency_ms) AS avg_ms,
                COUNT(*) AS total_calls
            FROM action_log
            WHERE latency_ms IS NOT NULL
              AND created_at > now() - interval '24 hours'
            """
        )).fetchone()
        latency = dict(latency) if latency else {}

        voice_latency = await (await conn.execute(
            """
            SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY
                       EXTRACT(EPOCH FROM (first_audio_ts - user_end_ts)) * 1000) AS median_ms,
                   PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY
                       EXTRACT(EPOCH FROM (first_audio_ts - user_end_ts)) * 1000) AS p95_ms,
                   COUNT(*) AS sampled_turns
            FROM voice_turns
            WHERE first_audio_ts >= user_end_ts
              AND created_at > now() - interval '24 hours'
            """
        )).fetchone()

        # Status counts
        status_counts = await (await conn.execute(
            """
            SELECT status, COUNT(*) AS cnt
            FROM action_log
            WHERE created_at > now() - interval '24 hours'
            GROUP BY status
            """
        )).fetchall()
        status_counts = {r["status"]: r["cnt"] for r in status_counts}

        # Verification rate
        verification = await (await conn.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE verified = true) AS verified_count,
                COUNT(*) FILTER (WHERE status = 'committed' AND tool = 'confirm_action') AS total_verified
            FROM action_log
            WHERE created_at > now() - interval '24 hours'
            """
        )).fetchone()
        verification = dict(verification) if verification else {}

        # Completion rate (committed / (committed + failed + rejected))
        completion = await (await conn.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE status = 'committed' AND tool = 'confirm_action') AS committed,
                COUNT(*) FILTER (WHERE tool = 'confirm_action' AND status IN ('failed', 'error', 'rejected', 'duplicate_suspected')) AS failed,
                COUNT(*) AS total_writes
            FROM action_log
            WHERE tool IN ('confirm_action', 'propose_sale', 'propose_repayment', 'propose_purchase_order')
              AND created_at > now() - interval '24 hours'
            """
        )).fetchone()
        completion = dict(completion) if completion else {}

    total = (completion.get("committed", 0) + completion.get("failed", 0))
    completion_rate = (
        completion.get("committed", 0) / total if total > 0 else None
    )

    verified_total = verification.get("total_verified", 0)
    verification_rate = (
        verification.get("verified_count", 0) / verified_total
        if verified_total > 0
        else None
    )

    return {
        "latency": {
            "median_ms": latency.get("median_ms"),
            "p95_ms": latency.get("p95_ms"),
            "avg_ms": latency.get("avg_ms"),
            "total_calls": latency.get("total_calls"),
        },
        "voice_latency": dict(voice_latency),
        "status_counts": status_counts,
        "completion_rate": completion_rate,
        "verification_rate": verification_rate,
    }


@router.get("/summary")
async def daily_summary_endpoint(date: str | None = None):
    from app.services.summary import get_daily_summary
    from datetime import date as date_cls
    async with get_conn() as conn:
        d = date_cls.fromisoformat(date) if date else None
        return await get_daily_summary(conn, d)
