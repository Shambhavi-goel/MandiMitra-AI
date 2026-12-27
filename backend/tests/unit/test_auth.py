import httpx
from app.main import app
from app.config import settings


async def test_demo_pin_protects_transaction_endpoints():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost:8000") as client:
        response = await client.post("/api/pending/fake/confirm")
        assert response.status_code == 401
        assert (await client.post("/api/session/login", json={"pin": "not-the-pin"})).status_code == 401
        assert (await client.post("/api/session/login", json={"pin": settings.demo_pin})).status_code == 200
        assert (await client.get("/api/session")).json() == {"authenticated": True}
        assert (await client.post("/api/dev/reset", headers={"Origin": "https://example.com"})).status_code == 403
