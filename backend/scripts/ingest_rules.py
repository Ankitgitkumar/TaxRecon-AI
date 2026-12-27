"""Chunk data/gst_rules/*.md, embed and upsert into rule_chunks. Safe to run repeatedly.

Run from backend/:  python -m scripts.ingest_rules
"""

import sys

from app.config import settings
from app.db import SessionLocal, init_db
from app.services.rules_rag import ingest_rules


def main() -> int:
    if not init_db():
        print("FAIL: database is not reachable. Start it with: docker compose up -d db")
        return 1
    with SessionLocal() as db:
        count = ingest_rules(db, settings.rules_dir)
    print(f"Ingested {count} rule chunks from {settings.rules_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
