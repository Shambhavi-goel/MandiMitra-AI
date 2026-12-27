"""Transactional tool dispatcher for the local retail assistant."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.db import get_conn
from app.services import pending as pending_svc
from app.services.inventory import get_stock_info
from app.services.ledger import (
    commit_repayment,
    get_all_customers,
    get_customer_balance,
    propose_repayment,
)
from app.services.procurement import (
    commit_purchase_order,
    propose_purchase_order,
    suggest_reorder,
)
from app.services.resolver import resolve_customer, resolve_product
from app.services.sales import commit_sale, propose_sale
from app.services.summary import get_daily_summary, get_top_debtors
from app.services.verify import verify_repayment, verify_sale, verify_purchase_order
from app.voice.confirm_gate import SessionState, gate_allows
from app.voice.events import broadcast

logger = logging.getLogger(__name__)

async def _log_action(
    conn,
    session_id: str,
    tool: str,
    args: dict,
    result: dict,
    status: str,
    verified: bool | None,
    latency_ms: int,
) -> None:
    await conn.execute(
        """
        INSERT INTO action_log (session_id, tool, args, result, status, verified, latency_ms)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            session_id, tool,
            json.dumps(args), json.dumps(result, default=str),
            status, verified, latency_ms,
        ),
    )


async def dispatch_tool(
    session: SessionState,
    tool_name: str,
    args: dict[str, Any],
    *,
    dashboard_approval: bool = False,
) -> dict[str, Any]:
    """Execute and audit atomically. Broadcast only after the database commits.

    dashboard_approval is a trusted HTTP/UI path, never a model tool argument.
    """
    t0 = time.monotonic()
    events = []

    async def emit(kind, data):
        events.append((kind, data))

    try:
        async with get_conn() as conn:
            try:
                async with conn.transaction():
                    result = await _run_tool(session, conn, tool_name, args, emit, dashboard_approval)
            except Exception:
                logger.exception("Tool %s failed", tool_name)
                events.clear()
                result = {"status": "failed", "reason": "Transaction failed or records changed. No changes saved."}
            status = result.get("status", "ok")
            latency_ms = int((time.monotonic() - t0) * 1000)
            await _log_action(conn, session.id, tool_name, args, result, status, result.get("verified"), latency_ms)
    except Exception:
        logger.exception("Database or audit unavailable")
        return {"status": "failed", "reason": "Database unavailable; outcome could not be confirmed"}

    for kind, data in events:
        await broadcast(kind, data)
    await broadcast("action_log", {"session_id": session.id, "tool": tool_name,
                                    "status": status, "latency_ms": latency_ms,
                                    "verified": result.get("verified")})
    return result


async def _run_tool(
    session: SessionState,
    conn,
    tool_name: str,
    args: dict,
    emit,
    dashboard_approval: bool,
) -> dict:
    shop_id = settings.shop_id

    if tool_name == "find_product":
        res = await resolve_product(
            conn, args["query"],
            context_ids=session.context_product_ids(),
        )
        if res.status == "resolved":
            session.add_product_context(res.match["id"])
            return {
                "status": "resolved",
                "product": {
                    "id": res.match["id"],
                    "name": res.match["name"],
                    "unit": res.match["unit"],
                    "price_rupees": res.match["price_paise"] / 100,
                    "stock_qty": float(res.match["stock_qty"]),
                },
            }
        elif res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "candidates": [{"id": c["id"], "name": c["name"]} for c in res.candidates],
            }
        return {"status": "not_found", "detail": f"No product found for '{args['query']}'"}

    elif tool_name == "find_customer":
        res = await resolve_customer(
            conn, args["query"],
            context_ids=session.context_customer_ids(),
        )
        if res.status == "resolved":
            session.add_customer_context(res.match["id"])
            return {
                "status": "resolved",
                "customer": {
                    "id": res.match["id"],
                    "name": res.match["name"],
                    "balance_rupees": res.match["balance_paise"] / 100,
                    "credit_limit_rupees": res.match["credit_limit_paise"] / 100,
                },
            }
        elif res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "candidates": [
                    {"id": c["id"], "name": c["name"], "locality": c.get("locality")}
                    for c in res.candidates
                ],
            }
        return {"status": "not_found", "detail": f"No customer found for '{args['query']}'"}

    elif tool_name == "get_stock":
        prod_res = await resolve_product(
            conn, args["product"],
            context_ids=session.context_product_ids(),
            read_only=True,
        )
        if prod_res.status == "not_found":
            return {"status": "not_found", "detail": f"Product not found: '{args['product']}'"}
        if prod_res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "candidates": [{"id": c["id"], "name": c["name"]} for c in prod_res.candidates],
            }
        stock = await get_stock_info(conn, prod_res.match["id"])
        session.add_product_context(prod_res.match["id"])
        return {
            "status": "ok",
            "product": stock["name"],
            "stock_qty": float(stock["stock_qty"]),
            "unit": stock["unit"],
            "threshold": float(stock["reorder_threshold"]),
            "low_stock": bool(stock["low_stock"]),
            "sold_7d": float(stock["sold_7d"] or 0),
            "price_rupees": stock["price_paise"] / 100,
        }

    elif tool_name == "get_customer_balance":
        cust_res = await resolve_customer(
            conn, args["customer"],
            context_ids=session.context_customer_ids(),
        )
        if cust_res.status == "not_found":
            return {"status": "not_found", "detail": f"Customer not found: '{args['customer']}'"}
        if cust_res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "candidates": [
                    {"id": c["id"], "name": c["name"], "locality": c.get("locality")}
                    for c in cust_res.candidates
                ],
            }
        bal = await get_customer_balance(conn, cust_res.match["id"])
        session.add_customer_context(cust_res.match["id"])
        return {
            "status": "ok",
            "customer": bal["name"],
            "balance_rupees": bal["balance_paise"] / 100,
            "credit_limit_rupees": bal["credit_limit_paise"] / 100,
        }

    elif tool_name == "propose_sale":
        result = await propose_sale(
            conn,
            session_id=session.id,
            items_raw=args["items"],
            customer=args.get("customer"),
            credit_rupees=args.get("credit_rupees"),
            paid_rupees=args.get("paid_rupees"),
            context_product_ids=session.context_product_ids(),
            context_customer_ids=session.context_customer_ids(),
        )
        if result.get("status") == "needs_confirmation":
            token = result["token"]
            pa_state = await pending_svc.get_pending(conn, token)
            if pa_state:
                from app.voice.confirm_gate import PendingState
                session.pending.clear()
                session.model_spoke = False
                session.pending[token] = PendingState(
                    token=token,
                    action_type="sale",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await emit("pending_created", {
                "token": token,
                "summary": result["summary"],
                "session_id": session.id,
                "expires_at": pa_state["expires_at"].isoformat(),
                "action_type": "sale",
            })
        return result

    elif tool_name == "propose_repayment":
        result = await propose_repayment(
            conn,
            session_id=session.id,
            customer=args["customer"],
            amount_rupees=args["amount_rupees"],
            context_customer_ids=session.context_customer_ids(),
        )
        if result.get("status") == "needs_confirmation":
            token = result["token"]
            pa_state = await pending_svc.get_pending(conn, token)
            if pa_state:
                from app.voice.confirm_gate import PendingState
                session.pending.clear()
                session.model_spoke = False
                session.pending[token] = PendingState(
                    token=token,
                    action_type="repayment",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await emit("pending_created", {
                "token": token,
                "summary": result["summary"],
                "session_id": session.id,
                "expires_at": pa_state["expires_at"].isoformat(),
                "action_type": "repayment",
            })
        return result

    elif tool_name == "suggest_reorder":
        prod_res = await resolve_product(
            conn, args["product"],
            context_ids=session.context_product_ids(),
        )
        if prod_res.status == "not_found":
            return {"status": "not_found", "detail": f"Product not found: '{args['product']}'"}
        if prod_res.status == "ambiguous":
            return {
                "status": "ambiguous",
                "candidates": [{"id": c["id"], "name": c["name"]} for c in prod_res.candidates],
            }
        return await suggest_reorder(conn, prod_res.match["id"], session.id)

    elif tool_name == "propose_purchase_order":
        result = await propose_purchase_order(
            conn,
            session_id=session.id,
            draft_po_id=int(args["draft_po_id"]),
            qty=args.get("qty"),
        )
        if result.get("status") == "needs_confirmation":
            token = result["token"]
            pa_state = await pending_svc.get_pending(conn, token)
            if pa_state:
                from app.voice.confirm_gate import PendingState
                session.pending.clear()
                session.model_spoke = False
                session.pending[token] = PendingState(
                    token=token,
                    action_type="po",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await emit("pending_created", {
                "token": token,
                "summary": result["summary"],
                "session_id": session.id,
                "expires_at": pa_state["expires_at"].isoformat(),
                "action_type": "po",
            })
        return result

    elif tool_name == "confirm_action":
        token = args["token"]
        if not dashboard_approval:
            allowed, reason = gate_allows(session, token)
            if not allowed:
                return {"status": "rejected", "reason": reason}

        # Serialize confirmations/cancellations of each pending action.
        pa = await pending_svc.get_pending(conn, token, lock=True)
        if not pa or pa["session_id"] != session.id:
            return {"status": "rejected", "reason": "unknown_token"}
        if pa["status"] != "pending":
            return {"status": "rejected", "reason": f"action_already_{pa['status']}"}
        if pa["expires_at"] <= datetime.now(timezone.utc):
            await pending_svc.expire_stale(conn)
            return {"status": "rejected", "reason": "expired"}

        action_type = pa["action_type"]
        payload = json.loads(pa["payload"]) if isinstance(pa["payload"], str) else pa["payload"]
        # Prevent identical proposals in different sessions racing to commit.
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))", (pa["fingerprint"],))
        if await pending_svc.check_duplicate(conn, pa["fingerprint"], action_type):
            await pending_svc.cancel_pending(conn, token)
            session.pending.pop(token, None)
            await emit("cancelled", {"token": token})
            return {"status": "duplicate_suspected", "reason": "Identical transaction was recently recorded"}

        if action_type == "sale":
            receipt = await commit_sale(conn, pa, session.id)
            verification = await verify_sale(conn, receipt["sale_id"], payload)
            # Read remaining quantities in the same verified transaction.
            remaining = []
            for item in payload["items"]:
                stock = await get_stock_info(conn, item["product_id"])
                if stock:
                    remaining.append({"product": stock["name"], "qty": float(stock["stock_qty"]), "unit": stock["unit"]})
            receipt["remaining_stock"] = remaining
        elif action_type == "repayment":
            receipt = await commit_repayment(conn, pa, session.id)
            verification = await verify_repayment(
                conn, payload["customer_id"], payload["amount_paise"],
                payload["balance_after_paise"], receipt["ledger_id"],
            )
        elif action_type == "po":
            receipt = await commit_purchase_order(conn, pa, session.id)
            verification = await verify_purchase_order(conn, payload)
        else:
            return {"status": "failed", "reason": "unknown_action_type"}

        if receipt.get("status") != "committed" or not verification["verified"]:
            raise ValueError(f"Verification failed: {verification}")
        receipt["verified"] = True
        await emit("committed", {"token": token, "action_type": action_type, "verified": True})
        if action_type == "sale":
            await emit("stock_changed", {"shop_id": settings.shop_id})
        session.pending.pop(token, None)
        return receipt

    elif tool_name == "cancel_action":
        token = args["token"]
        pa = await pending_svc.get_pending(conn, token, lock=True)
        if not pa or pa["session_id"] != session.id or pa["status"] != "pending":
            return {"status": "rejected", "reason": "no_pending_action"}
        await pending_svc.cancel_pending(conn, token)
        session.pending.pop(token, None)
        await emit("cancelled", {"token": token})
        return {"status": "cancelled"}

    elif tool_name == "get_daily_summary":
        date_str = args.get("date")
        from datetime import date as date_cls
        d = date_cls.fromisoformat(date_str) if date_str else None
        return await get_daily_summary(conn, d)

    elif tool_name == "get_top_debtors":
        limit = int(args.get("limit", 5))
        debtors = await get_top_debtors(conn, limit)
        return {"status": "ok", "debtors": debtors}

    else:
        return {"status": "error", "detail": f"Unknown tool: {tool_name}"}
