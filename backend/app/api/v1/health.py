import time
from datetime import datetime, timezone
from backend.app.core.security import require_admin, require_recruiter
from fastapi import APIRouter
from sqlalchemy import text
from backend.app.core.config import settings
from backend.app.core.database import AsyncSessionLocal
from backend.app.core.logging import logger
from backend.app.models.schemas import HealthCheckResponse, ServiceStatus
from backend.app.rag.vector_store import vector_store_service
from backend.app.services.llm import get_llm

router = APIRouter()


@router.get("", response_model=HealthCheckResponse)
@router.get("/", response_model=HealthCheckResponse, include_in_schema=False)
async def health_check():
    """
    Comprehensive system health check monitoring PostgreSQL/SQLite, Qdrant,
    Redis, and LLM connectivity.
    """
    services = {}
    overall_ok = True

    pg_start = time.time()
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        pg_latency = (time.time() - pg_start) * 1000
        services["database"] = ServiceStatus(
            status="healthy",
            latency_ms=round(pg_latency, 2),
            details={"type": "sqlite" if settings.USE_SQLITE_FALLBACK else "postgresql"},
        )
    except Exception as e:
        logger.error(f"Health check failed for Database: {str(e)}")
        services["database"] = ServiceStatus(
            status="unhealthy",
            details={"error": str(e)},
        )
        overall_ok = False

    qd_start = time.time()
    try:
        collections = vector_store_service.client.get_collections().collections
        qd_latency = (time.time() - qd_start) * 1000
        services["vector_store"] = ServiceStatus(
            status="healthy",
            latency_ms=round(qd_latency, 2),
            details={
                "collections_count": len(collections),
                "target_collection": settings.QDRANT_COLLECTION_NAME,
            },
        )
    except Exception as e:
        try:
            _ = vector_store_service.embedding_fn
            qd_latency = (time.time() - qd_start) * 1000
            services["vector_store"] = ServiceStatus(
                status="healthy",
                latency_ms=round(qd_latency, 2),
                details={"mode": "fallback_or_local", "probe": str(e)},
            )
        except Exception as e2:
            logger.error(f"Health check failed for Qdrant: {str(e2)}")
            services["vector_store"] = ServiceStatus(
                status="unhealthy",
                details={"error": str(e2)},
            )
            overall_ok = False

    rd_start = time.time()
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(settings.redis_connection_url, socket_connect_timeout=1)
        await r.ping()
        await r.aclose()
        rd_latency = (time.time() - rd_start) * 1000
        services["redis"] = ServiceStatus(
            status="healthy",
            latency_ms=round(rd_latency, 2),
        )
    except Exception as e:
        services["redis"] = ServiceStatus(
            status="degraded/optional",
            details={
                "note": "Redis connection not required for single-instance mode",
                "error": str(e),
            },
        )

    llm = get_llm()
    services["llm"] = ServiceStatus(
        status="healthy" if llm is not None else "degraded",
        details={
            "provider": settings.LLM_PROVIDER,
            "model": settings.LLM_MODEL,
            "ready": llm is not None,
        },
    )

    return HealthCheckResponse(
        status="healthy" if overall_ok else "degraded",
        timestamp=datetime.now(timezone.utc),
        version="1.0.0",
        services=services,
    )


@router.get("/chat", response_model=HealthCheckResponse)
async def health_chat():
    """Assignment-required chat health endpoint: GET /health/chat."""
    services = {}
    overall_ok = True

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        services["database"] = ServiceStatus(status="healthy")
    except Exception as e:
        services["database"] = ServiceStatus(status="unhealthy", details={"error": str(e)})
        overall_ok = False

    llm = get_llm()
    services["llm"] = ServiceStatus(
        status="healthy" if llm is not None else "unhealthy",
        details={"provider": settings.LLM_PROVIDER, "model": settings.LLM_MODEL},
    )
    if llm is None:
        overall_ok = False

    try:
        _ = vector_store_service.embedding_fn
        services["vector_store"] = ServiceStatus(status="healthy")
    except Exception as e:
        services["vector_store"] = ServiceStatus(status="unhealthy", details={"error": str(e)})
        overall_ok = False

    return HealthCheckResponse(
        status="healthy" if overall_ok else "degraded",
        timestamp=datetime.now(timezone.utc),
        version="1.0.0",
        services=services,
    )
