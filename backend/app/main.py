from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from backend.app.core.config import settings
from backend.app.core.logging import configure_logging
from backend.app.api.router import api_router

configure_logging()

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Allow CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")

# Mount compatibility `/api` prefix so older clients still work
try:
    app.include_router(api_router, prefix="/api")
except Exception:
    pass


# Compatibility shim endpoints (convenience paths)
from fastapi import UploadFile, File, HTTPException, Request
from fastapi.responses import StreamingResponse


@app.get("/api/health")
async def api_health():
    from backend.app.api.v1.health import health_check
    return await health_check()


@app.post("/api/chat-stream")
async def compatibility_chat_stream(request: Request):
    """Compatibility POST chat stream that returns SSE from ChatService.stream_chat."""
    data = await request.json()
    from backend.app.services.chat_service import chat_service
    message = data.get("message")
    session_id = data.get("session_id")
    document_ids = data.get("document_ids")
    generator = chat_service.stream_chat(message, session_id, document_ids)
    return StreamingResponse(generator, media_type="text/event-stream")

# Root health check
@app.get("/health")
async def health_root():
    return {"status": "ok", "service": "Advanced RAG Backend"}
