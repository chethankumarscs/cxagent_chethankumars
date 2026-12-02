"""Embedding generation with caching.

Embeddings are the single largest recurring ingest cost, so identical text is
embedded once and reused. The cache key is a hash of the text and the model id, so
switching embedding models correctly invalidates everything.
"""
from __future__ import annotations

import json
import sqlite3

from ..util.ids import stable_hash
from ..util.log import get_logger

log = get_logger("rag.embeddings")


class Embedder:
    def __init__(self, router, conn: sqlite3.Connection | None = None, model_tag: str = "default"):
        self.router = router
        self.conn = conn
        self.model_tag = model_tag
        if conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS embedding_cache ("
                "key TEXT PRIMARY KEY, vector TEXT NOT NULL, dims INTEGER NOT NULL)"
            )
            conn.commit()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        keys = [stable_hash(self.model_tag, t, length=32) for t in texts]
        cached: dict[str, list[float]] = {}
        if self.conn:
            placeholders = ",".join("?" * len(keys))
            rows = self.conn.execute(
                f"SELECT key, vector FROM embedding_cache WHERE key IN ({placeholders})", keys  # noqa: S608
            ).fetchall()
            cached = {r["key"]: json.loads(r["vector"]) for r in rows}

        missing_idx = [i for i, k in enumerate(keys) if k not in cached]
        if missing_idx:
            fresh = self.router.embed([texts[i] for i in missing_idx])
            for slot, vec in zip(missing_idx, fresh, strict=False):
                cached[keys[slot]] = vec
                if self.conn:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO embedding_cache (key, vector, dims) VALUES (?,?,?)",
                        (keys[slot], json.dumps(vec), len(vec)),
                    )
            if self.conn:
                self.conn.commit()
            log.debug("embedded %d new texts, %d served from cache", len(missing_idx), len(texts) - len(missing_idx))

        return [cached[k] for k in keys]

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]
