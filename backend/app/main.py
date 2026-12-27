"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app.config import settings
from app.db import close_pool, init_pool
from app.voice.events import event_stream, subscribe, unsubscribe
from app.api.auth import COOKIE, authenticated, router as auth_router

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_pool()
    logger.info("Database pool initialised")
    yield
    await close_pool()
    logger.info("Database pool closed")


app = FastAPI(
    title="MandiMitra AI",
    description="Voice-driven business operations agent for micro-retailers",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Restrict operator access, including dashboard approvals and demo reset.
LOCAL_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"}

@app.middleware("http")
async def require_operator(request: Request, call_next):
    path = request.url.path
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin not in LOCAL_ORIGINS:
            return JSONResponse({"detail": "Untrusted origin"}, status_code=403)
    public = {"/api/session/login", "/api/session", "/api/dev/health"}
    if (path.startswith("/api/") or path == "/events") and path not in public:
        if request.method != "OPTIONS" and not authenticated(request.cookies.get(COOKIE)):
            return JSONResponse({"detail": "Operator sign-in required"}, status_code=401)
    return await call_next(request)


app.include_router(auth_router)

# Register routers
from app.api.products import router as products_router
from app.api.customers import router as customers_router
from app.api.sales import router as sales_router
from app.api.pending import router as pending_router
from app.api.purchase_orders import router as po_router
from app.api.actions import router as actions_router
from app.api.dev import router as dev_router

app.include_router(products_router)
app.include_router(customers_router)
app.include_router(sales_router)
app.include_router(pending_router)
app.include_router(po_router)
app.include_router(actions_router)
app.include_router(dev_router)


# SSE stream
@app.get("/events")
async def sse_events():
    q = subscribe()

    async def stream():
        try:
            async for chunk in event_stream(q):
                yield chunk
        finally:
            unsubscribe(q)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# Voice WebSocket
@app.websocket("/ws/voice")
async def voice_ws(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if (origin and origin not in LOCAL_ORIGINS) or not authenticated(websocket.cookies.get(COOKIE)):
        await websocket.close(code=1008)
        return
    from app.voice.gateway import handle_voice_ws
    await handle_voice_ws(websocket)


@app.get("/")
async def root():
    return {"message": "MandiMitra AI backend", "version": "0.1.0"}


@app.get("/health")
async def health():
    return {"status": "ok"}
