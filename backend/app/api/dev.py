"""Development utilities: reset DB for demo/testing."""
import os
from fastapi import APIRouter, HTTPException
from app.db import get_conn

router = APIRouter(prefix="/api/dev", tags=["dev"])


@router.post("/reset")
async def reset_db():
    """Re-seed the database. DISABLED in production (set DISABLE_DEV_RESET=1)."""
    if os.getenv("DISABLE_DEV_RESET"):
        raise HTTPException(403, "Dev reset is disabled")

    seed_path = os.path.join(os.path.dirname(__file__), "..", "models", "seed.sql")
    schema_path = os.path.join(os.path.dirname(__file__), "..", "models", "schema.sql")

    with open(schema_path) as f:
        schema_sql = f.read()
    with open(seed_path) as f:
        seed_sql = f.read()

    async with get_conn() as conn:
        # Truncate all tables
        await conn.execute("""
            TRUNCATE TABLE
                voice_turns, action_log, pending_actions,
                purchase_order_items, purchase_orders,
                inventory_movements, ledger_entries,
                sale_items, sales,
                customers, products, suppliers
            RESTART IDENTITY CASCADE
        """)
        # Re-run seed
        await conn.execute(seed_sql)

    return {"status": "reset", "message": "Database re-seeded successfully"}


@router.get("/health")
async def health():
    async with get_conn() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}
