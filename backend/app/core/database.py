from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base
from backend.app.core.config import settings
from backend.app.core.logging import logger

# Initialize Declarative Base for ORM Entities
Base = declarative_base()

# Configure SQLAlchemy Async Engine
db_url = getattr(settings, "async_database_url", "sqlite+aiosqlite:///./crag_dev.db")
engine_kwargs = {
    "echo": getattr(settings, "DEBUG", False),
    "future": True,
}

# Add pool parameters only for non-sqlite connections
if not str(db_url).startswith("sqlite"):
    engine_kwargs.update({
        "pool_size": 20,
        "max_overflow": 10,
        "pool_pre_ping": True,
        "pool_recycle": 3600,
    })

engine = create_async_engine(db_url, **engine_kwargs)

# Async Session Factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency for yielding an async database session per request.
    Handles automatic rollback on failure and clean closing.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            logger.error(f"Database session error: {str(e)}", exc_info=True)
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Creates tables in the database if they do not exist.
    """
    try:
        async with engine.begin() as conn:
            # Import models to ensure they are registered with Base metadata
            import backend.app.models.entities  # noqa: F401
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database schema initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize database schema: {str(e)}", exc_info=True)
        # Note: If PostgreSQL is temporarily down on first start, don't crash hard if in debug mode
        if not settings.DEBUG:
            raise
