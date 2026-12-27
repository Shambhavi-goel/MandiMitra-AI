"""Single-operator local demo authentication (not production identity management)."""
from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.config import settings

router = APIRouter(prefix="/api/session", tags=["session"])
COOKIE = "mandimitra_session"
TTL = timedelta(hours=8)
_sessions: dict[str, datetime] = {}


def authenticated(token: str | None) -> bool:
    if not token:
        return False
    expiry = _sessions.get(token)
    if not expiry or expiry <= datetime.now(timezone.utc):
        _sessions.pop(token, None)
        return False
    return True


class Login(BaseModel):
    pin: str = Field(min_length=1, max_length=128)


@router.post("/login")
async def login(body: Login, request: Request, response: Response):
    if not secrets.compare_digest(body.pin.encode(), settings.demo_pin.encode()):
        raise HTTPException(401, "Incorrect operator PIN")
    for token in list(_sessions):
        authenticated(token)
    token = secrets.token_urlsafe(32)
    _sessions[token] = datetime.now(timezone.utc) + TTL
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=int(TTL.total_seconds()))
    return {"authenticated": True}


@router.get("")
async def session_status(request: Request):
    return {"authenticated": authenticated(request.cookies.get(COOKIE))}
