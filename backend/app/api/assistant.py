"""Authenticated local-only command and microphone transcription endpoints."""
from __future__ import annotations

import hashlib
import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.api.auth import COOKIE
from app.config import settings
from app.voice.confirm_gate import SessionState
from app.voice.gateway import dispatch_tool
from app.voice.local_intent import parse_command
from app.voice.offline_stt import MAX_AUDIO_BYTES, SpeechUnavailable, model_ready, transcribe
from app.voice.hindi_reply import HELP_HI, reply_hi
from app.voice.local_tts import MAX_TTS_CHARS, VoiceUnavailable, hindi_voice_ready, synthesize_hindi

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/assistant", tags=["offline assistant"])


class CommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=600)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TTS_CHARS)


def _money(value) -> str:
    return f"₹{float(value):,.2f}".removesuffix(".00")


def _quantity(value) -> str:
    return f"{float(value):g}"


def reply_for(tool: str, result: dict, follow_up: str | None = None) -> str:
    status = result.get("status", "ok")
    if status == "needs_confirmation":
        follow = f" After approving, check the remaining stock of {follow_up}." if follow_up else ""
        return f"Please review: {result['summary']}. Nothing has been committed. Use the Approve or Reject card.{follow}"
    if status == "ambiguous":
        candidates = result.get("candidates", [])
        if not candidates:
            candidates = [c for item in result.get("ambiguous_items", []) for c in item["candidates"]]
        names = ", ".join(dict.fromkeys(c["name"] for c in candidates))
        return f"Please clarify the full name: {names}." if names else "Please clarify the name."
    if status == "insufficient_stock":
        return f"Insufficient stock of {result['product']}. Available: {result['available']} {result['unit']}. No sale saved."
    if status == "duplicate_suspected":
        return "A matching transaction was recorded recently. No duplicate was saved."
    if status in {"not_low", "suggestion_ready"}:
        if status == "not_low":
            return f"{result['product']} has sufficient stock: {_quantity(result['stock_qty'])} {result['unit']}."
        note = f" {result['note']}" if result.get("note") else ""
        return (f"{result['product']} is low: {_quantity(result['current_stock'])} {result['unit']} left. "
                f"Suggested order: {_quantity(result['suggested_qty'])} {result['unit']} for {_money(result['est_cost_rupees'])}. "
                f"Draft order #{result['draft_po_id']} was saved, not sent.{note}")
    if status not in {"ok", "resolved"}:
        return str(result.get("detail") or result.get("reason") or "Cannot complete this request. No transaction was committed.")
    if tool == "get_stock":
        low = " Below the reorder threshold." if result["low_stock"] else ""
        return f"{result['product']}: {_quantity(result['stock_qty'])} {result['unit']} in stock, {_money(result['price_rupees'])} per unit.{low}"
    if tool == "get_customer_balance":
        return f"{result['customer']} has {_money(result['balance_rupees'])} outstanding."
    if tool == "get_daily_summary":
        low = result.get("low_stock", [])
        names = ", ".join(item["name"] for item in low[:4])
        return (f"Today: {result['num_bills']} bills, {_money(result['total_rupees'])} sales, "
                f"{_money(result['new_udhaar_rupees'])} new udhaar, "
                f"{_money(result['repayments_rupees'])} repayments. "
                f"{len(low)} low stock items{': ' + names if names else ''}.")
    return "Request completed."


@router.get("/status")
async def status():
    return {"mode": "offline", "speech_ready": model_ready(), "typed_commands": True,
            "speech_model": f"Whisper {settings.offline_model_size.title()}",
            "speech_model_size": settings.offline_model_size, "beam_size": settings.offline_beam_size,
            "hindi_voice_ready": hindi_voice_ready()}


@router.post("/speak")
async def speak_hindi(body: SpeakRequest):
    try:
        audio = await run_in_threadpool(synthesize_hindi, body.text)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except VoiceUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/transcribe")
async def transcribe_audio(request: Request, language: Literal["auto", "hi", "en"] = "auto"):
    # Stream bytes with an upper bound; no raw audio is written to disk.
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Recording is too large. Keep commands under 20 seconds.")
        data.extend(chunk)
    try:
        transcript, detected = await run_in_threadpool(transcribe, bytes(data), None if language == "auto" else language)
    except SpeechUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        logger.exception("Local speech transcription failed")
        raise HTTPException(503, "Local speech recognition failed. Try a shorter recording or type your command.")
    if not transcript:
        raise HTTPException(422, "No clear speech detected. Try again or type your command.")
    return {"text": transcript, "language": detected}


@router.post("/command")
async def command(body: CommandRequest, request: Request):
    """Typed or explicitly reviewed transcript only; voice never commits writes."""
    try:
        parsed = parse_command(body.text)
    except ValueError as exc:
        return {"tool": None, "result": {"status": "clarify"}, "reply": str(exc), "reply_hi": HELP_HI}
    token = request.cookies.get(COOKIE, "")
    # Session ID stays scoped to this signed-in operator without exposing cookie.
    session = SessionState(id="local_" + hashlib.sha256(token.encode()).hexdigest()[:32])
    result = await dispatch_tool(session, parsed.tool, parsed.args)
    return {"tool": parsed.tool, "result": result, "reply": reply_for(parsed.tool, result, parsed.after_stock),
            "reply_hi": reply_hi(parsed.tool, result, parsed.after_stock)}
