import os
import sys
import time
from contextlib import asynccontextmanager

# Add project root directory to sys.path so 'backend.app...' imports work regardless of execution folder
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from backend.app.core.config import settings
from backend.app.core.database import init_db
from backend.app.core.logging import logger

# Import API router after settings to avoid import-time cycles
from backend.app.api.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan event handler:
    Initializes database tables and verifies vector store connectivity on startup.
    """
    logger.info("Initializing Enterprise Multi-Agent CRAG System...")
    try:
        # Ensure upload directory exists before handling uploads
        try:
            from pathlib import Path
            upload_path = Path(settings.UPLOAD_DIR)
            upload_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Ensured upload directory exists: {upload_path.resolve()}")
        except Exception as _e:
            logger.warning(f"Could not ensure upload directory: {str(_e)}")

        await init_db()
        # Safe SQLite migration for User.is_active and User.created_by
        try:
            from sqlalchemy import text
            from backend.app.core.database import AsyncSessionLocal
            async with AsyncSessionLocal() as mig_db:
                for col_sql in (
                    "ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1",
                    "ALTER TABLE users ADD COLUMN created_by VARCHAR(255)",
                    "UPDATE users SET role = 'admin' WHERE email = 'recruiter@enterpriseats.com'",
                ):
                    try:
                        await mig_db.execute(text(col_sql))
                        await mig_db.commit()
                    except Exception:
                        await mig_db.rollback()
        except Exception:
            pass

        # Seed default recruiter account if not present
        try:
            import os
            from sqlalchemy import select
            from backend.app.core.database import AsyncSessionLocal
            from backend.app.core.security import hash_password
            from backend.app.models.entities import User

            rec_email = os.getenv("RECRUITER_EMAIL", "recruiter@enterpriseats.com").strip().lower()
            rec_pass = os.getenv("RECRUITER_PASSWORD", "Recruiter@123")
            async with AsyncSessionLocal() as seed_db:
                existing = await seed_db.execute(select(User).where(User.email == rec_email))
                if not existing.scalar_one_or_none():
                    seed_db.add(User(
                        full_name="Lead Recruiter",
                        email=rec_email,
                        hashed_password=hash_password(rec_pass),
                        role="admin",
                    ))
                    await seed_db.commit()
        except Exception as _seed_err:
            logger.warning(f"Recruiter seed skipped: {_seed_err}")

    except Exception as e:
        logger.error(f"Database initialization warning on startup: {str(e)}")

    yield

    logger.info("Shutting down Enterprise Multi-Agent CRAG System...")
    try:
        from backend.app.rag.vector_store import vector_store_service
        if hasattr(vector_store_service.client, "close"):
            vector_store_service.client.close()
    except Exception:
        pass


api_v1_prefix = getattr(settings, "API_V1_STR", "/api/v1")

app = FastAPI(
    title=getattr(settings, "PROJECT_NAME", "CRAG System"),
    description="Production-Ready Multi-Agent Corrective RAG (CRAG) System with LangGraph, Qdrant, and Hybrid Retrieval",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url=f"{api_v1_prefix}/openapi.json",
    lifespan=lifespan,
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000
    response.headers["X-Process-Time-Ms"] = f"{process_time:.2f}"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled server error on {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs for details."},
    )


# Mount API V1 routes
app.include_router(api_router, prefix=api_v1_prefix)
# Also mount a compatibility `/api` prefix so older clients or rewrites still work
if api_v1_prefix != "/api":
    try:
        app.include_router(api_router, prefix="/api")
        logger.info("Mounted compatibility API prefix: /api")
    except Exception:
        logger.warning("Could not mount compatibility /api prefix")


# --- Compatibility shim endpoints ---
from fastapi import UploadFile, File, HTTPException
from backend.app.services.document_service import document_service
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.schemas import DocumentResponse


@app.post("/api/v1/documents/upload")
@app.post("/api/documents/upload")
async def compatibility_upload(file: UploadFile = File(...)):
    """Compatibility upload endpoint that delegates to the DocumentService."""
    async with AsyncSessionLocal() as db:
        try:
            doc = await document_service.ingest_document(file=file, db=db)
            return DocumentResponse.model_validate(doc)
        except Exception as e:
            logger.error(f"Compatibility upload failed: {str(e)}", exc_info=True)
            raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/chat/stream")
@app.post("/api/chat-stream")
async def compatibility_chat_stream(request: dict):
    """Compatibility POST chat stream that returns SSE from ChatService.stream_chat.

    Accepts JSON body: {"message": str, "session_id": Optional[str], "document_ids": Optional[List[str]]}
    """
    from backend.app.services.chat_service import chat_service
    message = request.get("message")
    session_id = request.get("session_id")
    document_ids = request.get("document_ids")
    generator = chat_service.stream_chat(message, session_id, document_ids)
    return StreamingResponse(generator, media_type="text/event-stream")


@app.post("/api/v1/chat")
@app.post("/api/chat")
async def compatibility_chat(request: dict):
    """Compatibility non-streaming chat endpoint delegating to ChatService.execute_chat.

    Accepts JSON body: {"message": str, "session_id": Optional[str], "document_ids": Optional[List[str]]}
    """
    from backend.app.services.chat_service import chat_service
    message = request.get("message")
    session_id = request.get("session_id")
    document_ids = request.get("document_ids")
    async with AsyncSessionLocal() as db:
        result = await chat_service.execute_chat(message, session_id, document_ids, db)
    return result


@app.get("/", tags=["Root"])
async def root():
    return {
        "project": getattr(settings, "PROJECT_NAME", "CRAG System"),
        "version": "1.0.0",
        "status": "operational",
        "docs": "/docs",
        "api_v1": api_v1_prefix,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=getattr(settings, "APP_HOST", "127.0.0.1"),
        port=getattr(settings, "APP_PORT", 8000),
    )
