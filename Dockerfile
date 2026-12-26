# Hugging Face Spaces / all-in-one production image
# Exposes the Next.js UI on port 7860; proxies /api/v1 to FastAPI on 8000.

FROM node:18-bookworm AS frontend-builder
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ .
ENV NEXT_TELEMETRY_DISABLED=1
ENV BACKEND_INTERNAL_URL=http://127.0.0.1:8000
RUN npm run build

FROM python:3.11-slim-bookworm

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libpq-dev \
    ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_18.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY scripts/spaces_start.sh /app/spaces_start.sh
RUN chmod +x /app/spaces_start.sh

# Next.js standalone output
COPY --from=frontend-builder /frontend/public /app/frontend/public
COPY --from=frontend-builder /frontend/.next/standalone /app/frontend
COPY --from=frontend-builder /frontend/.next/static /app/frontend/.next/static

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    LLM_PROVIDER=google \
    LLM_MODEL=gemini-2.0-flash \
    EMBEDDING_PROVIDER=huggingface \
    EMBEDDING_MODEL=BAAI/bge-small-en-v1.5 \
    HF_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5 \
    EMBEDDING_DIM=384 \
    USE_SQLITE_FALLBACK=true \
    USE_LOCAL_QDRANT_STORAGE=true \
    LOCAL_QDRANT_PATH=/data/qdrant_storage \
    UPLOAD_DIR=/data/uploaded_documents \
    ASYNC_DATABASE_URL=sqlite+aiosqlite:////data/crag.db \
    CORS_ORIGINS=* \
    PORT=7860 \
    BACKEND_INTERNAL_URL=http://127.0.0.1:8000 \
    NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production

RUN mkdir -p /data/qdrant_storage /data/uploaded_documents

EXPOSE 7860

CMD ["/app/spaces_start.sh"]
