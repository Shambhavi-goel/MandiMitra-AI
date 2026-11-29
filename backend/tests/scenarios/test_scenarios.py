"""
Tool-level scenario tests: scripted tool-call sequences against dispatch_tool.
These tests require a running PostgreSQL instance.

Run with:
    DATABASE_URL=postgresql://mandi:mandi@localhost:5432/mandi pytest tests/scenarios/ -v

Skip in CI if no DB available by setting NO_DB=1.
"""
import os
import pytest
import asyncio

pytestmark = pytest.mark.skipif(
    os.getenv("NO_DB") == "1",
    reason="Requires running PostgreSQL",
)


@pytest.fixture(scope="module")
async def db_conn():
    """Module-scoped DB connection for scenario tests."""
    from app.db import init_pool, close_pool, get_conn
    await init_pool()
    async with get_conn() as conn:
        yield conn
    await close_pool()


@pytest.fixture(autouse=True)
async def reset_db(db_conn):
    """Re-seed before each scenario test."""
    import os
    seed_path = os.path.join(
        os.path.dirname(__file__), "..", "..", "app", "models", "seed.sql"
    )
    with open(seed_path) as f:
        seed_sql = f.read()

    await db_conn.execute("""
        TRUNCATE TABLE
            voice_turns, action_log, pending_actions,
            purchase_order_items, purchase_orders,
            inventory_movements, ledger_entries,
            sale_items, sales,
            customers, products, suppliers
        RESTART IDENTITY CASCADE
    """)
    await db_conn.execute(seed_sql)


class TestWorkflowA:
    """Voice-based sale and inventory update."""

    async def test_cash_sale_decrements_stock(self, db_conn):
        from app.services.sales import propose_sale, commit_sale
        from app.services import pending as pending_svc

        # Get initial stock for rice (product id=1)
        stock_before = float((await (await db_conn.execute(
            "SELECT stock_qty FROM products WHERE id=1"
        )).fetchone())["stock_qty"])

        # Propose sale
        result = await propose_sale(
            db_conn,
            session_id="test-sess-01",
            items_raw=[{"product": "chawal", "qty": 2, "unit": "kg"}],
        )
        assert result["status"] == "needs_confirmation", result

        pa = await pending_svc.get_pending(db_conn, result["token"])
        receipt = await commit_sale(db_conn, pa, "test-sess-01")

        assert receipt["status"] == "committed"
        assert receipt["total_rupees"] == 120  # 2 kg × Rs 60

        stock_after = float((await (await db_conn.execute(
            "SELECT stock_qty FROM products WHERE id=1"
        )).fetchone())["stock_qty"])
        assert stock_after == stock_before - 2

    async def test_sale_with_credit_creates_ledger_entry(self, db_conn):
        from app.services.sales import propose_sale, commit_sale
        from app.services import pending as pending_svc

        bal_before = (await (await db_conn.execute(
            "SELECT balance_paise FROM customers WHERE id=1"
        )).fetchone())["balance_paise"]

        result = await propose_sale(
            db_conn,
            session_id="test-sess-02",
            items_raw=[{"product": "chawal", "qty": 1}],
            customer="Ramesh",
            credit_rupees=60,
        )
        assert result["status"] == "needs_confirmation"

        pa = await pending_svc.get_pending(db_conn, result["token"])
        receipt = await commit_sale(db_conn, pa, "test-sess-02")
        assert receipt["status"] == "committed"

        # Ledger entry created
        entry = await (await db_conn.execute(
            "SELECT * FROM ledger_entries WHERE customer_id=1 ORDER BY id DESC LIMIT 1"
        )).fetchone()
        assert entry is not None
        assert entry["kind"] == "credit"
        assert entry["amount_paise"] == 6000

        # Balance updated
        bal_after = (await (await db_conn.execute(
            "SELECT balance_paise FROM customers WHERE id=1"
        )).fetchone())["balance_paise"]
        assert bal_after == bal_before + 6000

    async def test_insufficient_stock_returns_error(self, db_conn):
        from app.services.sales import propose_sale

        result = await propose_sale(
            db_conn,
            session_id="test-sess-03",
            items_raw=[{"product": "chawal", "qty": 9999}],
        )
        assert result["status"] == "insufficient_stock"

    async def test_unknown_product_returns_not_found(self, db_conn):
        from app.services.sales import propose_sale

        result = await propose_sale(
            db_conn,
            session_id="test-sess-04",
            items_raw=[{"product": "xyzzy_product_does_not_exist"}],
        )
        assert result["status"] == "not_found"


class TestWorkflowB:
    """Customer udhaar repayment."""

    async def test_repayment_reduces_balance(self, db_conn):
        from app.services.ledger import propose_repayment, commit_repayment
        from app.services import pending as pending_svc

        # Suresh Kumar (id=2) has balance_paise=75000
        result = await propose_repayment(
            db_conn,
            session_id="test-sess-10",
            customer="Suresh Kumar",
            amount_rupees=300,
        )
        assert result["status"] == "needs_confirmation"
        assert result["balance_before_rupees"] == 750
        assert result["balance_after_rupees"] == 450

        pa = await pending_svc.get_pending(db_conn, result["token"])
        receipt = await commit_repayment(db_conn, pa, "test-sess-10")
        assert receipt["status"] == "committed"

        bal = (await (await db_conn.execute(
            "SELECT balance_paise FROM customers WHERE id=2"
        )).fetchone())["balance_paise"]
        assert bal == 75000 - 30000

    async def test_repayment_exceeds_balance_rejected(self, db_conn):
        from app.services.ledger import propose_repayment

        result = await propose_repayment(
            db_conn,
            session_id="test-sess-11",
            customer="Deepak",  # balance = 0
            amount_rupees=100,
        )
        # Deepak has 0 balance — should return error
        assert result["status"] in ("error", "not_found")

    async def test_ambiguous_customer_requires_disambiguation(self, db_conn):
        from app.services.ledger import propose_repayment

        # 'Suresh' matches both Suresh Kumar and Suresh Yadav
        result = await propose_repayment(
            db_conn,
            session_id="test-sess-12",
            customer="Suresh",
            amount_rupees=100,
        )
        assert result["status"] == "ambiguous"
        assert len(result["candidates"]) >= 2


class TestWorkflowC:
    """Stock check and reorder."""

    async def test_suggest_reorder_for_low_stock(self, db_conn):
        from app.services.procurement import suggest_reorder
        from app.services.inventory import get_stock_info

        # Mustard Oil (id=4) has stock 8 < threshold 10 → low
        stock = await get_stock_info(db_conn, 4)
        assert stock["low_stock"]

        result = await suggest_reorder(db_conn, 4, "test-sess-20")
        assert result["status"] == "suggestion_ready"
        assert result["suggested_qty"] > 0
        assert result["draft_po_id"] is not None

    async def test_suggest_reorder_not_low(self, db_conn):
        from app.services.procurement import suggest_reorder

        # Rice (id=1) stock=45, threshold=20 → not low
        result = await suggest_reorder(db_conn, 1, "test-sess-21")
        assert result["status"] == "not_low"


class TestExceptionMatrix:
    """EX-01 to EX-08 scenarios."""

    async def test_ex01_ambiguous_product(self, db_conn):
        """EX-01: Product name unclear → ambiguous."""
        from app.services.resolver import resolve_product
        # 'oil' matches both mustard and sunflower
        res = await resolve_product(db_conn, "oil")
        assert res.status == "ambiguous"

    async def test_ex02_ambiguous_customer(self, db_conn):
        """EX-02: Similar customer names → ambiguous."""
        from app.services.resolver import resolve_customer
        res = await resolve_customer(db_conn, "Suresh")
        assert res.status == "ambiguous"

    async def test_ex03_insufficient_stock(self, db_conn):
        """EX-03: Quantity exceeds stock → insufficient_stock."""
        from app.services.sales import propose_sale
        result = await propose_sale(
            db_conn, "test-ex03",
            items_raw=[{"product": "chawal", "qty": 10000}],
        )
        assert result["status"] == "insufficient_stock"

    async def test_ex06_credit_balance_update(self, db_conn):
        """EX-06: Credit balance must be shown correctly in read-back."""
        from app.services.ledger import propose_repayment
        result = await propose_repayment(
            db_conn, "test-ex06",
            customer="Suresh Kumar",
            amount_rupees=100,
        )
        assert result["status"] == "needs_confirmation"
        assert "Rs 650" in result["summary"] or "650" in result["summary"]
