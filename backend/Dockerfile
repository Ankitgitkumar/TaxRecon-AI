FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
# CPU-only torch first: the default Linux wheel pulls in ~2 GB of CUDA libraries we don't need.
RUN pip install torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
    && pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts

EXPOSE 8000

# Create tables + load the GST rules knowledge base (idempotent), then serve.
CMD ["sh", "-c", "python -m scripts.ingest_rules; exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
