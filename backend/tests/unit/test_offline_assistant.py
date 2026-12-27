import httpx
from app.main import app
from app.config import settings


async def test_local_assistant_auth_and_transcription_review(monkeypatch):
    dispatched = []
    async def fake_dispatch(session, tool, args):
        assert tool == "get_stock"
        dispatched.append(tool)
        return {"status": "ok", "product": "Rice", "stock_qty": 45, "unit": "kg", "price_rupees": 60, "low_stock": False}

    def fake_transcribe(data, language):
        assert data == b"test audio"
        assert language == "hi"
        return "चावल कितना बचा है", "hi"

    monkeypatch.setattr("app.api.assistant.transcribe", fake_transcribe)
    monkeypatch.setattr("app.api.assistant.dispatch_tool", fake_dispatch)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        assert (await client.post("/api/assistant/command", json={"text":"Stock of rice"})).status_code == 401
        await client.post("/api/session/login", json={"pin":settings.demo_pin})
        model_status = (await client.get("/api/assistant/status")).json()
        assert model_status["speech_model_size"] == settings.offline_model_size
        assert model_status["beam_size"] == settings.offline_beam_size
        transcription = await client.post("/api/assistant/transcribe?language=hi", content=b"test audio")
        assert transcription.json() == {"text":"चावल कितना बचा है", "language":"hi"}
        assert dispatched == []
        response = await client.post("/api/assistant/command", json={"text":transcription.json()["text"]})
        assert response.json()["result"]["stock_qty"] == 45
        assert "45 किलो" in response.json()["reply_hi"]
        assert dispatched == ["get_stock"]
        refusal = await client.post("/api/assistant/command", json={"text":"haan"})
        assert refusal.json()["result"]["status"] == "clarify"
        assert "पुष्टि" in refusal.json()["reply_hi"]
