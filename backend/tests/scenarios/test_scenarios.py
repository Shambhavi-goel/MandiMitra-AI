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


@pytest.fixture
async def db_conn():
    """Per-test connection and pool in the same asyncio event loop."""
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
    await db_conn.commit()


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
            customer="Ramesh Kumar",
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
            items_raw=[{"product": "xyzzy_product_does_not_exist", "qty": 1}],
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

    async def test_brand_transcripts_resolve_actual_products_without_reseeding_aliases(self, db_conn):
        from app.services.resolver import resolve_product
        from app.voice.local_intent import parse_command
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        for text, expected, qty in (
            ("आशिर्वाद, आटा कितना बचा है", "Wheat Flour (Aashirvaad)", 12),
            ("सफोला, रिफिन, डोई कितना बचा है", "Refined Oil (Saffola)", 4),
            ("Stock of Wheat Flour (Shakti)", "Wheat Flour (Shakti)", 18),
        ):
            parsed = parse_command(text)
            result = await dispatch_tool(SessionState(id="brand-test"), parsed.tool, parsed.args)
            assert result["status"] == "ok", result
            assert result["product"] == expected
            assert result["stock_qty"] == qty

        ambiguous = await resolve_product(db_conn, "atta")
        assert ambiguous.status == "ambiguous"
        assert {c["name"] for c in ambiguous.candidates} == {
            "Wheat Flour (Aashirvaad)", "Wheat Flour (Shakti)"
        }
        unclear_write = await resolve_product(db_conn, "saffola refined डोई")
        assert unclear_write.status == "not_found"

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


class TestDispatcherSafety:
    """Exercise the actual gateway with a real database but no model or API key."""

    async def _proposal(self, session, tool, args):
        from app.voice.gateway import dispatch_tool
        result = await dispatch_tool(session, tool, args)
        assert result["status"] == "needs_confirmation", result
        return result["token"]

    async def _approve(self, session, token):
        from app.voice.gateway import dispatch_tool
        session.on_model_text("Read-back of the proposal")
        session.finish_model_turn()
        session.on_user_text("हाँ")
        return await dispatch_tool(session, "confirm_action", {"token": token})

    async def test_confirm_only_after_readback_and_explicit_yes(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        session = SessionState("strict-gate")
        token = await self._proposal(session, "propose_sale", {"items": [{"product": "chawal", "qty": 2}]})
        session.on_user_text("haan")
        assert (await dispatch_tool(session, "confirm_action", {"token": token}))["status"] == "rejected"
        session.on_model_text("Two kilos rice, Rs 120")
        session.finish_model_turn()
        session.on_user_text("yes, change it to one kilo")
        assert (await dispatch_tool(session, "confirm_action", {"token": token}))["status"] == "rejected"
        session.on_user_text("yes")
        receipt = await dispatch_tool(session, "confirm_action", {"token": token})
        assert receipt["status"] == "committed" and receipt["verified"]
        assert receipt["total_rupees"] == 120

    async def test_duplicate_repayment_across_sessions(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        first, second = SessionState("repay-first"), SessionState("repay-second")
        args = {"customer": "Suresh Kumar", "amount_rupees": 300}
        a = await self._proposal(first, "propose_repayment", args)
        b = await self._proposal(second, "propose_repayment", args)
        receipt = await self._approve(first, a)
        assert receipt["status"] == "committed" and receipt["verified"]
        replay = await self._approve(second, b)
        assert replay["status"] == "duplicate_suspected"
        duplicate = await dispatch_tool(SessionState("third"), "propose_repayment", args)
        assert duplicate["status"] == "duplicate_suspected"
        row = await (await db_conn.execute("SELECT balance_paise FROM customers WHERE id = 2")).fetchone()
        assert row["balance_paise"] == 45000

    async def test_rollback_when_stock_changes_after_proposal(self, db_conn):
        from app.voice.confirm_gate import SessionState

        session = SessionState("stock-race")
        token = await self._proposal(session, "propose_sale", {
            "items": [{"product": "chawal", "qty": 1}, {"product": "Maggi", "qty": 2}],
        })
        await db_conn.execute("UPDATE products SET stock_qty = 0 WHERE id = 6")
        await db_conn.commit()
        receipt = await self._approve(session, token)
        assert receipt["status"] == "failed"
        stock = await (await db_conn.execute("SELECT stock_qty FROM products WHERE id = 1")).fetchone()
        assert stock["stock_qty"] == 45
        rows = await (await db_conn.execute("SELECT count(*) n FROM sales WHERE session_id = %s", (session.id,))).fetchone()
        assert rows["n"] == 0

    async def test_expired_and_cross_session_tokens_cannot_commit(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        session = SessionState("token-owner")
        token = await self._proposal(session, "propose_sale", {"items": [{"product": "chawal", "qty": 1}]})
        other = SessionState("other")
        assert (await dispatch_tool(other, "cancel_action", {"token": token}))["status"] == "rejected"
        assert (await dispatch_tool(other, "confirm_action", {"token": token}, dashboard_approval=True))["status"] == "rejected"
        await db_conn.execute("UPDATE pending_actions SET expires_at = now() - interval '1 second' WHERE token = %s", (token,))
        await db_conn.commit()
        result = await dispatch_tool(session, "confirm_action", {"token": token}, dashboard_approval=True)
        assert result["status"] == "rejected"

    async def test_purchase_order_override_persists_verified(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        session = SessionState("po")
        suggestion = await dispatch_tool(session, "suggest_reorder", {"product": "mustard oil"})
        assert suggestion["status"] == "suggestion_ready"
        po_id = suggestion["draft_po_id"]
        token = await self._proposal(session, "propose_purchase_order", {"draft_po_id": po_id, "qty": 30})
        result = await self._approve(session, token)
        assert result["status"] == "committed" and result["verified"]
        item = await (await db_conn.execute("SELECT qty FROM purchase_order_items WHERE po_id = %s", (po_id,))).fetchone()
        assert item["qty"] == 30
        po = await (await db_conn.execute("SELECT status, total_paise FROM purchase_orders WHERE id = %s", (po_id,))).fetchone()
        assert po["status"] == "approved" and po["total_paise"] == 450000

    async def test_multi_action_credit_sale_stock_summary(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        session = SessionState("multi-action")
        token = await self._proposal(session, "propose_sale", {
            "customer": "Rohit Sharma", "items": [{"product": "mustard oil", "qty": 2}, {"product": "sugar", "qty": 1}],
            "credit_rupees": 200,
        })
        receipt = await self._approve(session, token)
        assert receipt["status"] == "committed" and receipt["verified"]
        assert receipt["total_rupees"] == 405
        assert receipt["credit_rupees"] == 200
        assert receipt["new_balance_rupees"] == 385
        stock = await dispatch_tool(session, "get_stock", {"product": "sugar"})
        assert stock["stock_qty"] == 18
        summary = await dispatch_tool(session, "get_daily_summary", {})
        assert summary["total_rupees"] >= 405
        assert summary["new_udhaar_rupees"] >= 200

    async def test_concurrent_confirmation_same_token_only_once(self, db_conn):
        from app.voice.gateway import dispatch_tool
        from app.voice.confirm_gate import SessionState

        session = SessionState("double-click")
        token = await self._proposal(session, "propose_repayment", {"customer": "Suresh Kumar", "amount_rupees": 100})
        results = await asyncio.gather(*[
            dispatch_tool(SessionState(session.id), "confirm_action", {"token": token}, dashboard_approval=True)
            for _ in range(2)
        ])
        assert sorted(r["status"] for r in results) == ["committed", "rejected"]
        balance = await (await db_conn.execute("SELECT balance_paise FROM customers WHERE id = 2")).fetchone()
        assert balance["balance_paise"] == 65000


class TestOfflineAssistantHTTP:
    """Real database through authenticated local command and approval routes."""
    async def test_local_workflows(self, db_conn):
        import httpx
        from app.main import app
        from app.config import settings

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:8000") as client:
            assert (await client.post("/api/session/login", json={"pin":settings.demo_pin})).status_code == 200

            async def send(command):
                response = await client.post("/api/assistant/command", json={"text":command})
                assert response.status_code == 200
                return response.json()

            stock = await send("चावल कितना बचा है")
            assert stock["result"]["stock_qty"] == 45
            sale = await send("Sell 2 kg rice to Ramesh Kumar")
            assert sale["result"]["status"] == "needs_confirmation"
            token = sale["result"]["token"]
            assert (await send("confirm"))["result"]["status"] == "clarify"
            before = await send("Stock of rice")
            assert before["result"]["stock_qty"] == 45
            approval = (await client.post(f"/api/pending/{token}/confirm")).json()
            assert approval["status"] == "committed" and approval["verified"]
            assert approval["remaining_stock"][0]["qty"] == 43
            assert (await send("Stock of rice"))["result"]["stock_qty"] == 43

            repay = await send("सुरेश कुमार ने तीन सौ रुपये दिए")
            assert repay["result"]["status"] == "needs_confirmation"
            token = repay["result"]["token"]
            assert (await client.post(f"/api/pending/{token}/confirm")).json()["verified"]
            assert (await send("Balance of Suresh Kumar"))["result"]["balance_rupees"] == 450

            reorder = await send("Reorder mustard oil")
            assert reorder["result"]["status"] == "suggestion_ready"
            draft = reorder["result"]["draft_po_id"]
            po = await send(f"Approve order {draft} qty 30")
            assert po["result"]["status"] == "needs_confirmation"
            token = po["result"]["token"]
            assert (await client.post(f"/api/pending/{token}/confirm")).json()["verified"]

            multi = await send("Rohit Sharma ko 2 litre mustard oil aur 1 kilo sugar diya, 200 udhaar mein add karo, aur sugar ka stock bhi check karna")
            assert multi["result"]["status"] == "needs_confirmation"
            token = multi["result"]["token"]
            receipt = (await client.post(f"/api/pending/{token}/confirm")).json()
            assert receipt["verified"]
            assert len(receipt["remaining_stock"]) == 2
            summary = await send("Today's summary")
            assert summary["result"]["new_udhaar_rupees"] >= 200
