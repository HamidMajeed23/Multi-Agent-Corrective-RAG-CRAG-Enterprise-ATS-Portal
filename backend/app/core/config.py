import os
from pathlib import Path
try:
    from pydantic import BaseSettings, Field, SecretStr
except Exception:
    # pydantic v2.13+ moved BaseSettings to pydantic-settings package
    from pydantic_settings import BaseSettings
    from pydantic import Field, SecretStr

class Settings(BaseSettings):
    # Allow extra environment variables to support permissive env files in tests
    model_config = {"extra": "allow"}
    # General
    APP_NAME: str = Field(default="Advanced RAG", env="APP_NAME")
    DEBUG: bool = Field(default=False, env="DEBUG")

    # FastAPI
    HOST: str = Field(default="0.0.0.0", env="HOST")
    PORT: int = Field(default=8000, env="PORT")

    # PostgreSQL
    POSTGRES_USER: str = Field(default="postgres", env="POSTGRES_USER")
    POSTGRES_PASSWORD: SecretStr = Field(default=SecretStr("postgres"), env="POSTGRES_PASSWORD")
    POSTGRES_DB: str = Field(default="postgres", env="POSTGRES_DB")
    POSTGRES_HOST: str = Field(default="postgres", env="POSTGRES_HOST")
    POSTGRES_PORT: int = Field(default=5432, env="POSTGRES_PORT")
    DATABASE_URL: str = Field(default="", env="DATABASE_URL")
    # Async DB URL used by SQLAlchemy async engine; defaults to local sqlite fallback
    async_database_url: str = Field(default="sqlite+aiosqlite:///./crag_dev.db", env="ASYNC_DATABASE_URL")

    # Qdrant
    QDRANT_HOST: str = Field(default="qdrant", env="QDRANT_HOST")
    QDRANT_PORT: int = Field(default=6333, env="QDRANT_PORT")
    QDRANT_COLLECTION: str = Field(default="rag_chunks", env="QDRANT_COLLECTION")

    # Redis
    REDIS_HOST: str = Field(default="redis", env="REDIS_HOST")
    REDIS_PORT: int = Field(default=6379, env="REDIS_PORT")
    REDIS_DB: int = Field(default=0, env="REDIS_DB")
    REDIS_PASSWORD: str = Field(default="", env="REDIS_PASSWORD")

    # Google AI Studio / Gemini (default LLM)
    GOOGLE_API_KEY: SecretStr = Field(default=SecretStr(""), env="GOOGLE_API_KEY")
    # OpenAI optional fallback
    OPENAI_API_KEY: SecretStr = Field(default=SecretStr(""), env="OPENAI_API_KEY")
    HF_API_TOKEN: SecretStr = Field(default=SecretStr(""), env="HF_API_TOKEN")

    # Reranker model
    RERANKER_MODEL_NAME: str = Field(default="cross-encoder/ms-marco-MiniLM-L-6-v2", env="RERANKER_MODEL_NAME")

    # Additional defaults (mirroring .env) to support tests and local runs
    PROJECT_NAME: str = Field(default="Enterprise Multi-Agent CRAG System", env="PROJECT_NAME")
    ENVIRONMENT: str = Field(default="production", env="ENVIRONMENT")
    APP_HOST: str = Field(default="0.0.0.0", env="APP_HOST")
    APP_PORT: int = Field(default=8000, env="APP_PORT")
    CORS_ORIGINS: str = Field(default="http://localhost:3000,http://127.0.0.1:3000", env="CORS_ORIGINS")

    POSTGRES_SERVER: str = Field(default="localhost", env="POSTGRES_SERVER")
    USE_SQLITE_FALLBACK: bool = Field(default=True, env="USE_SQLITE_FALLBACK")

    QDRANT_GRPC_PORT: int = Field(default=6334, env="QDRANT_GRPC_PORT")
    QDRANT_API_KEY: str = Field(default="", env="QDRANT_API_KEY")
    QDRANT_COLLECTION_NAME: str = Field(default="enterprise_knowledge_base", env="QDRANT_COLLECTION_NAME")
    USE_LOCAL_QDRANT_STORAGE: bool = Field(default=True, env="USE_LOCAL_QDRANT_STORAGE")
    LOCAL_QDRANT_PATH: str = Field(default="./qdrant_storage", env="LOCAL_QDRANT_PATH")

    OPENAI_BASE_URL: str = Field(default="https://api.openai.com/v1", env="OPENAI_BASE_URL")
    LLM_PROVIDER: str = Field(default="google", env="LLM_PROVIDER")
    LLM_MODEL: str = Field(default="gemini-2.0-flash", env="LLM_MODEL")
    LLM_TEMPERATURE: float = Field(default=0.0, env="LLM_TEMPERATURE")
    LLM_MAX_TOKENS: int = Field(default=2048, env="LLM_MAX_TOKENS")

    EMBEDDING_PROVIDER: str = Field(default="huggingface", env="EMBEDDING_PROVIDER")
    EMBEDDING_MODEL: str = Field(default="BAAI/bge-small-en-v1.5", env="EMBEDDING_MODEL")
    EMBEDDING_DIM: int = Field(default=384, env="EMBEDDING_DIM")
    HF_EMBEDDING_MODEL: str = Field(default="BAAI/bge-small-en-v1.5", env="HF_EMBEDDING_MODEL")

    RERANKER_PROVIDER: str = Field(default="sentence-transformers", env="RERANKER_PROVIDER")
    RERANKER_MODEL: str = Field(default="cross-encoder/ms-marco-MiniLM-L-6-v2", env="RERANKER_MODEL")
    RERANK_TOP_N: int = Field(default=4, env="RERANK_TOP_N")

    MAX_REWRITE_COUNT: int = Field(default=2, env="MAX_REWRITE_COUNT")
    RELEVANCE_SCORE_THRESHOLD: float = Field(default=0.35, env="RELEVANCE_SCORE_THRESHOLD")
    SIMILARITY_SCORE_THRESHOLD: float = Field(default=0.0, env="SIMILARITY_SCORE_THRESHOLD")
    VERIFICATION_SCORE_THRESHOLD: float = Field(default=0.75, env="VERIFICATION_SCORE_THRESHOLD")
    RETRIEVAL_TOP_K: int = Field(default=12, env="RETRIEVAL_TOP_K")
    MAX_CONTEXT_CHARS: int = Field(default=12000, env="MAX_CONTEXT_CHARS")

    CHUNK_SIZE: int = Field(default=600, env="CHUNK_SIZE")
    CHUNK_OVERLAP: int = Field(default=120, env="CHUNK_OVERLAP")

    HYBRID_SEARCH_DENSE_WEIGHT: float = Field(default=0.6, env="HYBRID_SEARCH_DENSE_WEIGHT")
    HYBRID_SEARCH_SPARSE_WEIGHT: float = Field(default=0.4, env="HYBRID_SEARCH_SPARSE_WEIGHT")
    RRF_K: int = Field(default=60, env="RRF_K")

    NEXT_PUBLIC_API_URL: str = Field(default="http://localhost:8000/api/v1", env="NEXT_PUBLIC_API_URL")
    # API routing
    API_V1_STR: str = Field(default="/api/v1", env="API_V1_STR")

    # Uploads
    UPLOAD_DIR: str = Field(default="./uploaded_documents", env="UPLOAD_DIR")

    @property
    def redis_connection_url(self) -> str:
        password = getattr(self, "REDIS_PASSWORD", "") or ""
        auth = f":{password}@" if password else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

# Instantiate a single settings object for the application
try:
    from dotenv import load_dotenv

    # repository root is three levels up from backend/app/core
    repo_root = Path(__file__).resolve().parents[3]
    env_candidates = (
        repo_root / ".env",
        repo_root / "backend" / ".env",
        Path.cwd() / ".env",
        repo_root / ".env.example",
    )
    for env_path in env_candidates:
        if env_path.exists():
            load_dotenv(env_path, override=False)
except Exception:
    pass

settings = Settings()

# Convenience property for CORS origins parsing
def _cors_origins_list():
    try:
        raw = settings.CORS_ORIGINS.strip()
        if raw == "*":
            return ["*"]
        return [s.strip() for s in raw.split(",") if s.strip()]
    except Exception:
        return ["http://localhost:3000"]

settings.cors_origins_list = _cors_origins_list()
