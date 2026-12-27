from io import BytesIO
from types import SimpleNamespace
import wave

import httpx
import pytest

from app.config import settings
from app.main import app
from app.voice import local_tts
from app.voice.hindi_reply import qty_hi, reply_hi, receipt_hi
from app.voice.local_intent import parse_command
from app.voice.retail_vocab import product_query


@pytest.mark.parametrize("spoken, expected", [
    ("आशिर्वाद, आटा कितना बचा है", "aashirvaad, atta"),
    ("सफोला, रिफिन, डोई कितना बचा है", "saffola, refined, डोई"),
    ("सैफोला रिफाइंड ऑयल का स्टॉक कितना है", "saffola refined oil"),
])
def test_observed_hindi_brand_transcriptions(spoken, expected):
    command = parse_command(spoken)
    assert command.tool == "get_stock"
    assert command.args["product"] == expected


def test_unclear_oil_alias_read_only():
    assert product_query("saffola, refined, डोई", read_only=True) == "saffola oil"
    assert product_query("saffola, refined, डोई", read_only=False) == "saffola refined डोई"


def test_hindi_stock_and_ambiguous_replies():
    message = reply_hi("get_stock", {"status": "ok", "product": "Refined Oil (Saffola)",
                       "stock_qty": 4, "unit": "litre", "price_rupees": 170, "low_stock": True})
    assert "सफोला" in message and "4 लीटर" in message and "170 रुपये" in message
    clarify = reply_hi("get_stock", {"status": "ambiguous", "candidates": [
        {"name": "Wheat Flour (Aashirvaad)"}, {"name": "Wheat Flour (Shakti)"}]})
    assert "आशीर्वाद आटा" in clarify and "शक्ति आटा" in clarify
    assert "पूरा नाम" in clarify


def test_hindi_pending_and_verified_reply_keeps_exact_amounts():
    assert qty_hi(12345.678, "kg") == "12345.678 किलो"
    proposal = {"status": "needs_confirmation", "customer": "Rohit Sharma",
                "items": [{"product_name": "Rice (Basmati)", "qty": 2, "unit": "kg"}],
                "total_rupees": 120, "paid_rupees": 40, "credit_rupees": 80}
    message = reply_hi("propose_sale", proposal)
    assert "रोहित शर्मा" in message and "2 किलो" in message
    assert "120 रुपये" in message and "नकद 40 रुपये" in message and "उधार 80 रुपये" in message
    assert "अभी लेनदेन दर्ज नहीं हुआ" in message
    assert "पुष्टि नहीं" in receipt_hi({"status": "committed", "verified": False})
    receipt = receipt_hi({"status": "committed", "verified": True, "total_rupees": 120,
                         "remaining_stock": [{"product": "Rice (Basmati)", "qty": 43, "unit": "kg"}]})
    assert "सत्यापित" in receipt and "43 किलो" in receipt


def _wav():
    stream = BytesIO()
    with wave.open(stream, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(22050)
        out.writeframes(b"\x00\x00" * 2205)
    return stream.getvalue()


def test_hindi_tts_uses_local_engine_and_valid_wav(monkeypatch):
    text = "आशीर्वाद आटा 12 किलो बचा है।"
    monkeypatch.setattr(local_tts.shutil, "which", lambda executable: "/usr/bin/espeak-ng")
    def fake_run(args, **kwargs):
        assert args[:3] == ["/usr/bin/espeak-ng", "-v", "hi"]
        assert "--stdin" in args and "--stdout" in args
        assert kwargs["input"] == text.encode("utf-8")
        assert kwargs["timeout"] == 20
        return SimpleNamespace(stdout=_wav())
    monkeypatch.setattr(local_tts.subprocess, "run", fake_run)
    with wave.open(BytesIO(local_tts.synthesize_hindi(text)), "rb") as audio:
        assert audio.getnframes() == 2205
        assert audio.getframerate() == 22050


async def test_hindi_audio_endpoint_requires_operator(monkeypatch):
    monkeypatch.setattr("app.api.assistant.synthesize_hindi", lambda _: _wav())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        assert (await client.post("/api/assistant/speak", json={"text": "नमस्ते"})).status_code == 401
        await client.post("/api/session/login", json={"pin": settings.demo_pin})
        response = await client.post("/api/assistant/speak", json={"text": "नमस्ते"})
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert response.headers["cache-control"] == "no-store"
        assert response.content.startswith(b"RIFF")
        assert (await client.post("/api/assistant/speak", json={"text": "x" * 1601})).status_code == 422
