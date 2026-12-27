"""FastAPI application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import settings
from app.db import db_is_up, init_db
from app.routers import auth, emails, reports, runs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not init_db():
        logger.error("Starting without a database; /api/health will report db=down.")
    yield


app = FastAPI(title="GST Reconciliation Agent", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(emails.router, prefix="/api")
app.include_router(reports.router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "db": "ok" if db_is_up() else "down",
        "llm_provider": settings.LLM_PROVIDER,
    }


def serve_frontend(target: FastAPI, dist: Path) -> None:
    """Serve the built React app (single-container deploy). Unknown paths fall back to index.html."""
    root = dist.resolve()

    @target.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            return FileResponse(file)
        return FileResponse(root / "index.html")


if settings.FRONTEND_DIST and (Path(settings.FRONTEND_DIST) / "index.html").is_file():
    serve_frontend(app, Path(settings.FRONTEND_DIST))
    logger.info("Serving frontend from %s", settings.FRONTEND_DIST)
