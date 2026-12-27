# Single-container image for free cloud hosting (e.g. Render): React UI + FastAPI API on one URL.
# Build from the repo root:  docker build -f deploy/Dockerfile -t gst-recon-ai .
# Slim on purpose (fits 512 MB RAM): no torch / sentence-transformers, hash embeddings for the rules search.

FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    EMBEDDING_PROVIDER=hash \
    CHECKPOINTER=postgres \
    DATA_DIR=/app/data \
    UPLOAD_DIR=/tmp/uploads \
    FRONTEND_DIST=/app/static
WORKDIR /app

COPY backend/requirements.txt .
RUN grep -viE '^(torch|sentence-transformers)==' requirements.txt > requirements-cloud.txt \
    && pip install -r requirements-cloud.txt

COPY backend/app ./app
COPY backend/scripts ./scripts
COPY data ./data
COPY --from=frontend /frontend/dist ./static

# Render provides $PORT. Tables + rules knowledge base are created on every start (idempotent).
CMD ["sh", "-c", "python -m scripts.ingest_rules; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
