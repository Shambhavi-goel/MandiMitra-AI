"""Voice gateway: WebSocket bridge between browser audio and Gemini Live."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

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
from app.services.verify import verify_repayment, verify_sale
from app.voice.confirm_gate import SessionState, gate_allows
from app.voice.events import broadcast
from app.voice.prompt import SYSTEM_PROMPT
from app.voice.tools import TOOL_DECLARATIONS

logger = logging.getLogger(__name__)

try:
    from google import genai
    from google.genai import types as gtypes

    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    logger.warning("google-genai not installed; voice gateway will be unavailable")


def _new_session_id() -> str:
    return "sess_" + uuid.uuid4().hex[:12]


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
    await broadcast("action_log", {
        "session_id": session_id,
        "tool": tool,
        "status": status,
        "latency_ms": latency_ms,
        "verified": verified,
    })


async def dispatch_tool(
    session: SessionState,
    tool_name: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """Route a Gemini tool call to the appropriate service and return the result."""
    t0 = time.monotonic()

    async with get_conn() as conn:
        try:
            result = await _run_tool(session, conn, tool_name, args)
            status = result.get("status", "ok")
            verified = result.get("verified")
        except Exception as exc:
            logger.exception("Tool %s failed", tool_name)
            result = {"status": "failed", "reason": str(exc)}
            status = "error"
            verified = None

        latency_ms = int((time.monotonic() - t0) * 1000)
        await _log_action(
            conn,
            session.id,
            tool_name,
            args,
            result,
            status,
            verified,
            latency_ms,
        )

    return result


async def _run_tool(
    session: SessionState,
    conn,
    tool_name: str,
    args: dict,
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
                from datetime import datetime
                session.pending[token] = PendingState(
                    token=token,
                    action_type="sale",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await broadcast("pending_created", {
                "token": token,
                "summary": result["summary"],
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
                session.pending[token] = PendingState(
                    token=token,
                    action_type="repayment",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await broadcast("pending_created", {
                "token": token,
                "summary": result["summary"],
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
                session.pending[token] = PendingState(
                    token=token,
                    action_type="po",
                    summary=result["summary"],
                    proposed_at=pa_state["proposed_at"],
                    expires_at=pa_state["expires_at"],
                )
            await broadcast("pending_created", {
                "token": token,
                "summary": result["summary"],
                "action_type": "po",
            })
        return result

    elif tool_name == "confirm_action":
        token = args["token"]
        allowed, reason = gate_allows(session, token)
        if not allowed:
            return {"status": "rejected", "reason": reason}

        pa = await pending_svc.get_pending(conn, token)
        if pa is None:
            return {"status": "rejected", "reason": "token_not_found"}
        if pa["status"] != "pending":
            return {"status": "rejected", "reason": f"action_already_{pa['status']}"}

        action_type = pa["action_type"]
        receipt = None
        verified = False

        if action_type == "sale":
            receipt = await commit_sale(conn, pa, session.id)
            if receipt.get("status") == "committed":
                v = await verify_sale(
                    conn, receipt["sale_id"],
                    json.loads(pa["payload"]) if isinstance(pa["payload"], str) else pa["payload"],
                )
                verified = v["verified"]
                receipt["verified"] = verified
                await broadcast("committed", {
                    "action_type": "sale",
                    "token": token,
                    "sale_id": receipt["sale_id"],
                    "verified": verified,
                })
                await broadcast("stock_changed", {"shop_id": settings.shop_id})

        elif action_type == "repayment":
            receipt = await commit_repayment(conn, pa, session.id)
            if receipt.get("status") == "committed":
                p = json.loads(pa["payload"]) if isinstance(pa["payload"], str) else pa["payload"]
                v = await verify_repayment(
                    conn,
                    p["customer_id"],
                    p["amount_paise"],
                    p["balance_after_paise"],
                )
                verified = v["verified"]
                receipt["verified"] = verified
                await broadcast("committed", {
                    "action_type": "repayment",
                    "token": token,
                    "verified": verified,
                })

        elif action_type == "po":
            receipt = await commit_purchase_order(conn, pa, session.id)
            if receipt.get("status") == "committed":
                verified = True
                receipt["verified"] = verified
                await broadcast("committed", {
                    "action_type": "po",
                    "token": token,
                    "po_id": receipt.get("po_id"),
                    "verified": verified,
                })

        # Remove from session pending
        session.pending.pop(token, None)
        return receipt or {"status": "failed", "reason": "unknown_action_type"}

    elif tool_name == "cancel_action":
        token = args["token"]
        await pending_svc.cancel_pending(conn, token)
        session.pending.pop(token, None)
        await broadcast("cancelled", {"token": token})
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


async def handle_voice_ws(websocket: WebSocket) -> None:
    """Main WebSocket handler for voice sessions."""
    await websocket.accept()
    session = SessionState(id=_new_session_id())

    if not GENAI_AVAILABLE:
        await websocket.send_json({
            "type": "error",
            "message": "google-genai package not installed on server",
        })
        await websocket.close()
        return

    client = genai.Client(api_key=settings.gemini_api_key)

    def live_config():
        return gtypes.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=SYSTEM_PROMPT,
            tools=[gtypes.Tool(function_declarations=TOOL_DECLARATIONS)],
            input_audio_transcription=gtypes.AudioTranscriptionConfig(),
            output_audio_transcription=gtypes.AudioTranscriptionConfig(),
            speech_config=gtypes.SpeechConfig(
                voice_config=gtypes.VoiceConfig(
                    prebuilt_voice_config=gtypes.PrebuiltVoiceConfig(
                        voice_name=settings.gemini_voice
                    )
                )
            ),
        )

    try:
        async with client.aio.live.connect(
            model=settings.gemini_live_model,
            config=live_config(),
        ) as live:

            async def mic_to_gemini():
                while True:
                    try:
                        msg = await websocket.receive()
                    except WebSocketDisconnect:
                        return

                    if "bytes" in msg and msg["bytes"]:
                        session.user_end_ts = datetime.now(timezone.utc)
                        await live.send_realtime_input(
                            audio=gtypes.Blob(
                                data=msg["bytes"],
                                mime_type="audio/pcm;rate=16000",
                            )
                        )
                    elif "text" in msg and msg["text"]:
                        ctrl = json.loads(msg["text"])
                        await _handle_control(session, live, websocket, ctrl)

            async def gemini_to_speaker():
                async for m in live.receive():
                    sc = m.server_content
                    if sc:
                        if sc.interrupted:
                            await websocket.send_json({"type": "interrupted"})

                        if sc.input_transcription and sc.input_transcription.text:
                            text = sc.input_transcription.text
                            session.on_user_text(text)
                            await websocket.send_json({
                                "type": "transcript",
                                "role": "user",
                                "text": text,
                            })
                            # Log voice turn
                            async with get_conn() as conn:
                                await conn.execute(
                                    "INSERT INTO voice_turns (session_id, role, text, user_end_ts) "
                                    "VALUES (%s, 'user', %s, %s)",
                                    (session.id, text, session.user_end_ts),
                                )

                        if sc.output_transcription and sc.output_transcription.text:
                            text = sc.output_transcription.text
                            session.on_model_text(text)
                            await websocket.send_json({
                                "type": "transcript",
                                "role": "assistant",
                                "text": text,
                            })

                        if sc.model_turn:
                            for part in sc.model_turn.parts:
                                if part.inline_data:
                                    if session.first_audio_ts is None:
                                        session.mark_first_audio()
                                    await websocket.send_bytes(part.inline_data.data)

                    if m.tool_call:
                        responses = []
                        for fc in m.tool_call.function_calls:
                            tool_args = dict(fc.args or {})
                            result = await dispatch_tool(session, fc.name, tool_args)
                            responses.append(
                                gtypes.FunctionResponse(
                                    id=fc.id,
                                    name=fc.name,
                                    response=result,
                                )
                            )
                            # Send tool result to dashboard
                            await websocket.send_json({
                                "type": "tool_result",
                                "tool": fc.name,
                                "result": result,
                            })
                        await live.send_tool_response(function_responses=responses)

            await asyncio.gather(mic_to_gemini(), gemini_to_speaker())

    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected: %s", session.id)
    except Exception as exc:
        logger.exception("Voice gateway error: %s", exc)
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass


async def _handle_control(session: SessionState, live, websocket: WebSocket, ctrl: dict) -> None:
    """Handle dashboard control messages (manual approve/reject)."""
    ctrl_type = ctrl.get("type")

    if ctrl_type == "approve":
        token = ctrl.get("token")
        if token:
            # Inject a fake affirmative turn so the gate passes
            session.on_user_text("haan kar do")
            result = await dispatch_tool(session, "confirm_action", {"token": token})
            await websocket.send_json({"type": "control_result", "action": "approve", "result": result})

    elif ctrl_type == "reject":
        token = ctrl.get("token")
        if token:
            result = await dispatch_tool(session, "cancel_action", {"token": token})
            await websocket.send_json({"type": "control_result", "action": "reject", "result": result})

    elif ctrl_type == "ping":
        await websocket.send_json({"type": "pong"})
