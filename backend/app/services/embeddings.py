"""Text embeddings: sentence-transformers (real) or a deterministic hash embedding (mock, offline)."""

import hashlib
import logging
import math
import re
from functools import lru_cache
from typing import Protocol

from app.config import settings

logger = logging.getLogger(__name__)

DIM = 384
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "in", "is", "it", "of", "on",
    "or", "that", "the", "this", "to", "was", "with", "not", "but", "can", "if", "its", "rs",
}


class Embedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _normalise(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class HashEmbedder:
    """Bag-of-words hashed into 384 signed buckets. Deterministic and offline; lexical, not semantic."""

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            if token in _STOPWORDS:
                continue
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "little") % DIM
            vec[index] += 1.0 if digest[4] & 1 else -1.0
        return _normalise(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer  # heavy import, only when needed

        logger.info("Loading embedding model %s", model_name)
        self.model = SentenceTransformer(model_name)
        self.query_prefix = BGE_QUERY_PREFIX if "bge" in model_name.lower() else ""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=True).tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.model.encode([self.query_prefix + text], normalize_embeddings=True)[0].tolist()


@lru_cache
def get_embedder() -> Embedder:
    if settings.embedding_provider == "hash":
        return HashEmbedder()
    return SentenceTransformerEmbedder(settings.EMBEDDING_MODEL)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0
