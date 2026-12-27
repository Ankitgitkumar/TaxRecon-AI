"""Application settings, loaded from backend/.env and environment variables."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    DATABASE_URL: str = "postgresql+psycopg://gst:gst@localhost:5432/gstrecon"

    LLM_PROVIDER: str = "mock"  # groq | ollama | mock
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    OLLAMA_BASE_URL: str = "http://localhost:11434/v1"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    LLM_TIMEOUT_SECONDS: float = 60.0

    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    # local = sentence-transformers, hash = offline hash embeddings (small RAM). Empty = hash only for mock.
    EMBEDDING_PROVIDER: str = ""
    CHECKPOINTER: str = "postgres"  # postgres | memory

    BUYER_STATE_CODE: str = "20"
    BUYER_NAME: str = "Diamond Electronics Pvt Ltd"

    DATA_DIR: Path = BACKEND_DIR.parent / "data"
    UPLOAD_DIR: Path = BACKEND_DIR / "uploads"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    # Built React app to serve from FastAPI (single-container cloud deploy). Unset in local dev.
    FRONTEND_DIST: Path | None = None

    @field_validator("DATABASE_URL")
    @classmethod
    def _psycopg_driver(cls, url: str) -> str:
        """Accept plain 'postgres://' / 'postgresql://' URLs (as Neon and Render show them)."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def embedding_provider(self) -> str:
        if self.EMBEDDING_PROVIDER:
            return self.EMBEDDING_PROVIDER.lower()
        return "hash" if self.LLM_PROVIDER.lower() == "mock" else "local"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def sample_dir(self) -> Path:
        return self.DATA_DIR / "sample"

    @property
    def rules_dir(self) -> Path:
        return self.DATA_DIR / "gst_rules"

    def run_dir(self, run_id: object) -> Path:
        """Upload folder of one run: <UPLOAD_DIR>/<run_id>/{invoices/*.pdf, gstr2b.json}."""
        return Path(self.UPLOAD_DIR) / str(run_id)

    def run_invoices_dir(self, run_id: object) -> Path:
        return self.run_dir(run_id) / "invoices"

    def run_gstr2b_path(self, run_id: object) -> Path:
        return self.run_dir(run_id) / "gstr2b.json"


settings = Settings()
