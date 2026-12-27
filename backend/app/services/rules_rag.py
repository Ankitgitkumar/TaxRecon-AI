"""GST rules knowledge base: chunk markdown notes, store embeddings, retrieve the top matches."""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import RuleChunk
from app.services.embeddings import cosine_similarity, get_embedder

logger = logging.getLogger(__name__)

TOP_K = 3


@dataclass
class RuleHit:
    source_file: str
    section: str
    content: str
    score: float


def chunk_markdown(text: str) -> list[tuple[str, str]]:
    """Split a note into (section title, chunk text) on '## ' headings. The '# ' title prefixes each chunk."""
    title_match = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else "GST rule"
    parts = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    chunks = []
    for part in parts:
        heading, _, body = part.partition("\n")
        body = " ".join(body.split())
        if body:
            section = f"{title} - {heading.strip()}"[:255]
            chunks.append((section, f"{title}\n{heading.strip()}: {body}"))
    return chunks


def ingest_rules(db: Session, rules_dir: Path) -> int:
    """Upsert every chunk (re-embedding with the current embedder) and drop stale ones. Idempotent."""
    files = sorted(rules_dir.glob("*.md"))
    records = [
        (f.name, section, content)
        for f in files
        for section, content in chunk_markdown(f.read_text(encoding="utf-8"))
    ]
    embeddings = get_embedder().embed_documents([content for _, _, content in records])

    existing = {(c.source_file, c.section): c for c in db.scalars(select(RuleChunk))}
    keep = set()
    for (source, section, content), vector in zip(records, embeddings):
        keep.add((source, section))
        chunk = existing.get((source, section))
        if chunk is None:
            db.add(RuleChunk(source_file=source, section=section, content=content, embedding=vector))
        else:
            chunk.content, chunk.embedding = content, vector
    for key, chunk in existing.items():
        if key not in keep:
            db.delete(chunk)
    db.commit()
    logger.info("Ingested %d rule chunks from %d files", len(records), len(files))
    return len(records)


def clear_rules(db: Session) -> None:
    db.execute(delete(RuleChunk))
    db.commit()


def search_rules(db: Session, query: str, k: int = TOP_K) -> list[RuleHit]:
    """Top-k chunks by cosine distance (pgvector on Postgres; plain Python elsewhere, e.g. SQLite tests)."""
    vector = get_embedder().embed_query(query)
    if db.get_bind().dialect.name == "postgresql":
        distance = RuleChunk.embedding.cosine_distance(vector)
        rows = db.execute(select(RuleChunk, distance.label("d")).order_by(distance).limit(k)).all()
        return [RuleHit(c.source_file, c.section, c.content, 1 - float(d)) for c, d in rows]

    scored = [
        RuleHit(c.source_file, c.section, c.content, cosine_similarity(vector, list(c.embedding)))
        for c in db.scalars(select(RuleChunk))
    ]
    return sorted(scored, key=lambda h: h.score, reverse=True)[:k]
