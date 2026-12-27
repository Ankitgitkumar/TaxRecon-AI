"""Database engine, sessions and schema creation."""

import logging
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)
_engine: Engine | None = None


def configure_engine(url: str | None = None) -> Engine:
    """(Re)bind the global engine. Tests call this to point at a temporary database."""
    global _engine
    url = url or settings.DATABASE_URL
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif url.startswith("postgresql+psycopg"):
        kwargs["connect_args"] = {"prepare_threshold": None}  # works behind PgBouncer poolers (e.g. Neon)
    if _engine is not None:
        _engine.dispose()
    _engine = create_engine(url, **kwargs)
    SessionLocal.configure(bind=_engine)
    return _engine


def get_engine() -> Engine:
    return _engine if _engine is not None else configure_engine()


def is_postgres() -> bool:
    return get_engine().dialect.name == "postgresql"


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _add_missing_run_columns(engine: Engine) -> None:
    """create_all does not add columns to a table that already exists. Add the ones newer code needs."""
    from sqlalchemy import inspect

    insp = inspect(engine)
    if not insp.has_table("runs"):
        return
    present = {col["name"] for col in insp.get_columns("runs")}
    statements: list[str] = []
    if "buyer_gstin" not in present:
        statements.append("ALTER TABLE runs ADD COLUMN buyer_gstin VARCHAR(15)")
    if "buyer_state_code" not in present:
        statements.append("ALTER TABLE runs ADD COLUMN buyer_state_code VARCHAR(2)")
    if "user_id" not in present:
        if engine.dialect.name == "postgresql":
            statements.append("ALTER TABLE runs ADD COLUMN user_id UUID REFERENCES users(id)")
        else:
            statements.append("ALTER TABLE runs ADD COLUMN user_id CHAR(32)")
        statements.append("CREATE INDEX IF NOT EXISTS ix_runs_user_id ON runs (user_id)")
    if not statements:
        return
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    logger.info("Added missing runs columns: %s", ", ".join(statements))


def init_db() -> bool:
    """Create the pgvector extension and all tables. Returns False (and logs) if the DB is down."""
    from app import models  # noqa: F401  (registers tables on Base.metadata)

    engine = get_engine()
    try:
        with engine.begin() as conn:
            if engine.dialect.name == "postgresql":
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(engine)
        _add_missing_run_columns(engine)
    except Exception as exc:  # noqa: BLE001
        logger.error("Database initialisation failed (is Postgres running?): %s", exc)
        return False
    logger.info("Database ready (%s)", engine.dialect.name)
    return True


def db_is_up() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


configure_engine()
